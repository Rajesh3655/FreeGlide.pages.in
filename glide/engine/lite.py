import base64
import json
import requests
from ..settings import MODEL, MAX_STEPS
from ..safety import SYSTEM, describe
from ..control.desktop import Stopped

def parse_action(text):
    start = text.find("{")
    if start < 0:
        raise RuntimeError("the model did not answer with an action")
    return json.JSONDecoder().raw_decode(text[start:])[0]


def ask_model(api_key, prompt, jpeg, audio, stop, note):
    def blob(kind, data):
        return {"inline_data": {"mime_type": kind, "data": base64.b64encode(data).decode()}}

    parts = [{"text": prompt}, blob("image/jpeg", jpeg)]
    if audio:
        parts.append(blob("audio/wav", audio))
    body = {"system_instruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json"}}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    for attempt in range(3):
        if stop.is_set():
            raise Stopped
        try:
            r = requests.post(url, json=body, headers={"x-goog-api-key": api_key}, timeout=60)
        except requests.RequestException as exc:
            raise RuntimeError("I'm offline. Check your connection and retry.") from exc
        if r.status_code not in (429, 503) or attempt == 2:
            break
        note("Google's free limit or server is busy. Waiting 30 seconds...")
        if stop.wait(30):
            raise Stopped
    if not r.ok:
        try:
            detail = r.json()["error"]["message"]
        except Exception:
            detail = r.text[:200]
        if "API key" in detail or r.status_code in (401,403):
            raise PermissionError("Google did not accept this key.")
        if r.status_code==429:
            raise RuntimeError("Lite quota exhausted. Try again after your limit resets.")
        raise RuntimeError(f"Google answered {r.status_code}. Please check model availability.")
    try:
        answer = r.json()["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError):
        raise RuntimeError("the model returned nothing")
    return parse_action("".join(p.get("text", "") for p in answer if not p.get("thought")))
