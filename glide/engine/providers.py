"""Provider-specific HTTP formats, one shared local safety and action loop."""
import base64
import hashlib
import json
import re
from urllib.parse import urlsplit

import requests
from . import connect
from .lite import parse_action
from ..control.guard import Stopped
from ..safety import SYSTEM
from ..settings import MODEL, load_key, test_key

NAMES = {"gemini":"Google Gemini","chatgpt":"ChatGPT","openai":"OpenAI API",
         "claude":"Claude","deepseek":"DeepSeek","router":"OpenRouter","custom":"OpenAI-compatible server"}
LINKS = {"gemini":"https://aistudio.google.com/apikey","openai":"https://platform.openai.com/api-keys",
         "claude":"https://platform.claude.com/settings/keys","deepseek":"https://platform.deepseek.com/api_keys",
         "router":"https://openrouter.ai/settings/keys","chatgpt":connect.USAGE}
BASE = {"openai":connect.API,"chatgpt":connect.API,"claude":"https://api.anthropic.com/v1",
        "deepseek":"https://api.deepseek.com","router":"https://openrouter.ai/api/v1"}
DEFAULTS = {"gemini":MODEL,"openai":"gpt-5-mini","claude":"claude-sonnet-5-6","deepseek":"deepseek-flash"}
GEMINI_MODELS = {"gemini-live-1":"Gemini Live 1 · continuous voice",MODEL:"Gemini Lite · "+MODEL}
LOCAL = {"127.0.0.1","localhost","::1"}


def endpoint(name, address=""):
    if name!="custom":
        return BASE[name]
    url = urlsplit(address)
    if (not url.hostname or url.username is not None or url.query or url.fragment or
            any(ch.isspace() or ch=="\\" for ch in address) or
            not (url.scheme=="https" or url.scheme=="http" and url.hostname in LOCAL)):
        raise ValueError("Enter an HTTPS API base URL, or use HTTP on localhost.")
    return address.rstrip("/")


def slot(name,address):
    if name=="gemini":
        return "Gemini"
    if name=="custom":
        return "server-"+hashlib.sha256(endpoint(name,address).encode()).hexdigest()
    return NAMES[name]


def credential(cfg):
    if cfg.provider=="chatgpt":
        with connect.locked():
            return "connected" if connect.read().get("account",{}).get("access_token") else ""
    if cfg.provider=="custom" and cfg.no_key:
        return "local" if urlsplit(endpoint("custom",cfg.endpoint)).hostname in LOCAL else ""
    return load_key(slot(cfg.provider,cfg.endpoint))


def headers(name, key):
    if name=="claude":
        return {"x-api-key":key,"anthropic-version":"2023-06-01"}
    return {"Authorization":"Bearer "+key} if key else {}


def check(resp,name):
    if resp.status_code in (401,403):
        raise PermissionError
    if resp.status_code==429:
        raise RuntimeError(NAMES[name]+" usage limit reached. Check your provider plan or switch providers.")
    if resp.status_code!=200:
        raise RuntimeError(f"{NAMES[name]} returned {resp.status_code}. Check the model, access and balance.")


def catalog(name,key,address=""):
    if name=="gemini":
        error = test_key(key)
        if error:
            raise ValueError(error)
        return GEMINI_MODELS
    url = endpoint(name,address)
    if name=="chatgpt":
        key = connect.token()
    elif not key and not (name=="custom" and urlsplit(url).hostname in LOCAL):
        raise ValueError("Enter an API key first.")
    hdr = headers(name,key)
    if name=="router":
        check(requests.get(url+"/key",headers=hdr,timeout=12,allow_redirects=False),name)
    resp = requests.get(url+"/models",headers=hdr,timeout=15,allow_redirects=False)
    check(resp,name)
    payload = resp.json()
    if name=="chatgpt":
        models = {}
        for m in payload["models"]:
            modalities = m.get("input_modalities") or ["image"]
            if m.get("visibility")!="list" or "image" not in modalities:
                continue
            code = m["slug"]
            title = m.get("display_name",code)
            models[code] = title+(" · Voice" if "audio" in modalities else "")
    else:
        models = {}
        for m in payload["data"]:
            code = m["id"]
            if name=="router":
                arch = m.get("architecture",{})
                if "image" not in arch.get("input_modalities",[]) or "text" not in arch.get("output_modalities",[]):
                    continue
            if name=="openai" and (not re.match(r"^gpt-(4o|4\.1|[5-9])",code) or
                    re.search("audio|search|realtime|transcribe|tts|image",code)):
                continue
            if name=="deepseek" and code!="deepseek-flash":
                continue
            models[code] = m.get("display_name") or m.get("name") or code
    if not models:
        raise ValueError("No compatible models found. Check your access and install a vision model if needed.")
    return models


def stream_result(response,stop):
    parts = []
    for raw in response.iter_lines():
        if stop.is_set():
            raise Stopped
        if not raw.startswith(b"data:"):
            continue
        message = raw[5:].strip()
        if message==b"[DONE]":
            break
        event = json.loads(message)
        kind = event.get("type")
        if kind=="response.output_text.delta":
            parts.append(event["delta"])
        if kind=="response.completed":
            if parts:
                return "".join(parts)
            return "".join(part.get("text","") for out in event["response"]["output"]
                           for part in out.get("content",[]) if part["type"]=="output_text")
        if kind in ("response.incomplete","response.failed","error"):
            raise RuntimeError("The model could not finish. Check your plan and try again.")
    raise RuntimeError("Incomplete reply. No action taken.")


def ask_provider(cfg,key,prompt,jpeg,stop):
    name = cfg.provider
    url = endpoint(name,cfg.endpoint)
    model = cfg.models[name]
    if name=="chatgpt":
        key = connect.token()
    if name=="custom" and cfg.no_key:
        key = ""
    media = base64.b64encode(jpeg).decode()
    image = "data:image/jpeg;base64,"+media
    body = {"model":model}
    stream = name in ("chatgpt","openai")
    if stream:
        url += "/responses"
        body.update(store=False,stream=True,instructions=SYSTEM,input=[{"role":"user","content":[
            {"type":"input_text","text":prompt},{"type":"input_image","image_url":image}]}])
    else:
        messages = []
        if name=="claude":
            url += "/messages"
            body.update(system=SYSTEM,max_tokens=1400)
            visual = {"type":"image","source":{"type":"base64","media_type":"image/jpeg","data":media}}
        else:
            url += "/chat/completions"
            messages.append({"role":"system","content":SYSTEM})
            visual = {"type":"image_url","image_url":{"url":image}}
        messages.append({"role":"user","content":[{"type":"text","text":prompt},visual]})
        body.update(messages=messages)
    if stop.is_set():
        raise Stopped
    try:
        with requests.post(url,headers=headers(name,key),json=body,timeout=(12,75),stream=stream,
                           allow_redirects=False) as response:
            check(response,name)
            if stream:
                content = stream_result(response,stop)
            elif name=="claude":
                content = "".join(b["text"] for b in response.json()["content"] if b["type"]=="text")
            else:
                content = response.json()["choices"][0]["message"]["content"]
        result = parse_action(content)
        if not isinstance(result,dict) or not result.get("action"):
            raise ValueError
        return result
    except requests.RequestException:
        raise RuntimeError("Provider connection failed. Check your network or server.") from None
    except (IndexError,KeyError,TypeError,ValueError):
        raise RuntimeError("No valid action returned. Select a model that supports images and JSON.") from None
