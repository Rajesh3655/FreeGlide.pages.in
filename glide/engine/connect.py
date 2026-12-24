"""System browser authorization. Tokens never enter the UI, logs or task history."""
import base64
import hashlib
import json
import os
import secrets
import time
import uuid
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlencode, urlsplit, parse_qs

import jwt
import keyring
import requests
from cryptography.fernet import Fernet
from filelock import FileLock

from ..settings import HOME

ISSUER = "https://auth.openai.com"
TOKEN = ISSUER + "/api/accounts/oauth/token"
API = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
USAGE = "https://chatgpt.com/settings/usage"
NEW = "dynamic_agent_client"


class ConnectError(RuntimeError):
    pass


class Callback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        self.request.settimeout(2)
        super().setup()

    def do_GET(self):
        url = urlsplit(self.path)
        args = parse_qs(url.query)
        valid = (url.path == "/auth/callback" and not url.netloc and
                 self.headers.get("Host") == self.server.host and
                 args.get("state")==[self.server.state] and
                 all(len(v)==1 for v in args.values()))
        if not valid:
            self.send_error(400, "Invalid callback")
            return
        self.server.result = {k:v[0] for k,v in args.items()}
        self.send_response(200)
        self.send_header("Content-Type","text/plain; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        self.wfile.write(b"Return to Freeglide to check your connection. You can close this tab.")


def authorize(route, cancel, host_id="", client_id=NEW):
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    nonce = secrets.token_urlsafe(32)
    with HTTPServer(("127.0.0.1",0), Callback) as server:
        server.timeout = .25
        server.result = None
        server.host = f"127.0.0.1:{server.server_port}"
        redirect = "http://" + server.host + "/auth/callback"
        server.state = secrets.token_urlsafe(32)
        query = dict(code_challenge=challenge,code_challenge_method="S256",state=server.state)
        if route=="chatgpt":
            base = ISSUER+"/api/accounts/authorize"
            query.update(client_id=client_id, response_type="code",redirect_uri=redirect, nonce=nonce,
                         scope=SCOPES,resource=API,ext_agent_host_id=host_id)
            if client_id==NEW:
                query["agent_name_hint"] = "Freeglide"
        elif route=="router":
            base = "https://openrouter.ai/auth"
            query.update(callback_url=redirect,key_label="Freeglide")
        else:
            raise ConnectError("Unknown login service.")
        if not webbrowser.open(base+"?"+urlencode(query)):
            raise ConnectError("Could not open the system browser.")
        end = time.monotonic()+180
        while server.result is None and not cancel.is_set() and time.monotonic()<end:
            server.handle_request()
        reply = server.result or {}
    if cancel.is_set() or "error" in reply or not reply.get("code"):
        raise ConnectError("Sign-in was cancelled or expired. You can try again.")
    if route=="router":
        response = requests.post("https://openrouter.ai/api/v1/auth/keys",json={
            "code":reply["code"],"code_verifier":verifier,"code_challenge_method":"S256"},
            allow_redirects=False,timeout=15)
        if response.status_code not in (200,201) or not response.json().get("key"):
            raise ConnectError("OpenRouter could not authorize this connection.")
        return response.json()["key"]
    issued = reply.get("client_id",client_id)
    if not issued or issued==NEW or client_id not in (NEW,issued):
        raise ConnectError("ChatGPT registration did not match. Please start again.")
    return issued, nonce, dict(grant_type="authorization_code",code=reply["code"],
                               code_verifier=verifier,redirect_uri=redirect)


def locked():
    HOME.mkdir(mode=0o700,exist_ok=True,parents=True)
    return FileLock(str(HOME/"chatgpt.lock"),timeout=25)


def vault(create=False):
    key = keyring.get_password("Freeglide","ChatGPT storage")
    if not key and create:
        key = Fernet.generate_key().decode()
        keyring.set_password("Freeglide","ChatGPT storage",key)
        if keyring.get_password("Freeglide","ChatGPT storage") != key:
            raise ConnectError("Unlock your system keyring to save this connection.")
    if not key:
        raise ConnectError("Unlock your keyring or reconnect ChatGPT.")
    return Fernet(key.encode())


def read():
    path = HOME/"chatgpt.bin"
    if not path.exists():
        return {}
    return json.loads(vault().decrypt(path.read_bytes()))


def write(data):
    tmp = HOME/"chatgpt.bin.tmp"
    tmp.write_bytes(vault(True).encrypt(json.dumps(data).encode()))
    os.replace(tmp,HOME/"chatgpt.bin")


def exchange(issued, grant, prior, nonce=None):
    response = requests.post(TOKEN,data=dict(grant,client_id=issued,resource=API),timeout=15,allow_redirects=False)
    if response.status_code != 200:
        raise ConnectError("ChatGPT authorization expired. Reconnect in AI provider.")
    data = response.json()
    scopes = data["scope"].split() if "scope" in data else prior.get("scopes",[]) if nonce is None else []
    if not {"resource.invoke","chatgpt.tokens.use.direct"}.issubset(scopes) or not data.get("access_token"):
        raise ConnectError("Allow ChatGPT plan usage when signing in, or use your OpenAI API key.")
    identity = dict(prior)
    if nonce or data.get("id_token"):
        token = data["id_token"]
        public = jwt.PyJWKClient(ISSUER+"/.well-known/jwks.json",timeout=8).get_signing_key_from_jwt(token)
        claims = jwt.decode(token,public.key,algorithms=["RS256","ES256"],issuer=ISSUER,
                            audience=issued,options={"require":["iss","aud","exp","sub","iat"]})
        if nonce and claims.get("nonce")!=nonce or prior.get("sub",claims["sub"])!=claims["sub"]:
            raise ConnectError("Unexpected ChatGPT account or sign-in response.")
        identity.update(sub=claims["sub"],email=claims.get("email",""),id_token=token)
    identity.update(client_id=issued,access_token=data["access_token"],scopes=scopes,
                    refresh_token=data.get("refresh_token",prior.get("refresh_token")),
                    expires=time.time()+int(data["expires_in"]))
    return identity


def login(cancel, another=False):
    with locked():
        data = read()
        if not data.get("host"):
            data["host"] = uuid.uuid4().urn
            write(data)
        old = {} if another else data.get("account",{})
        host = data["host"]
    issued, nonce, grant = authorize("chatgpt",cancel,host,old.get("client_id",NEW))
    with locked():
        data = read()
        if data.get("host")!=host or (data.get("account",{}) != old and not another):
            raise ConnectError("The saved connection changed. Please try again.")
        if not old and not data.get("account"):
            data["account"] = {"client_id":issued}
            write(data)
        account = exchange(issued,grant,old,nonce)
        if cancel.is_set():
            raise ConnectError("Sign-in cancelled.")
        data["account"] = account
        write(data)
        return account.get("email") or "ChatGPT"


def token():
    with locked():
        data = read()
        profile = data.get("account",{})
        if not profile.get("access_token"):
            raise ConnectError("Connect ChatGPT first.")
        if profile["expires"] < time.time()+90:
            if not profile.get("refresh_token"):
                raise ConnectError("Reconnect ChatGPT in AI provider.")
            profile = exchange(profile["client_id"],dict(grant_type="refresh_token",
                               refresh_token=profile["refresh_token"]),profile)
            data["account"] = profile
            write(data)
        return profile["access_token"]


def sign_out():
    with locked():
        data = read()
        account = data.get("account",{})
        refresh = account.get("refresh_token")
        revoked = not refresh
        try:
            if refresh:
                discovery = requests.get(ISSUER+"/.well-known/openid-configuration",timeout=8,
                                         allow_redirects=False).json()
                endpoint = discovery["revocation_endpoint"]
                if endpoint.startswith(ISSUER+"/"):
                    resp = requests.post(endpoint,data=dict(token=refresh,token_type_hint="refresh_token",
                        client_id=account["client_id"]),allow_redirects=False,timeout=8)
                    revoked = resp.status_code==200
        except (requests.RequestException, KeyError, ValueError):
            pass
        if account:
            data["account"] = {k:account[k] for k in ("sub","client_id") if k in account}
            write(data)
        return revoked
