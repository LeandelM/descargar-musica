import json
import os
from typing import Optional, Tuple
from config import API_BASE_URL

try:
    import requests  # type: ignore
except Exception:  # very minimal fallback via urllib
    requests = None
    import urllib.request, urllib.error


TOKENS_FILE = os.path.join(os.path.dirname(__file__), "tokens.json")


def _save_tokens(data: dict):
    with open(TOKENS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)


def _load_tokens() -> Optional[dict]:
    if not os.path.exists(TOKENS_FILE):
        return None
    try:
        with open(TOKENS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def login(email: str, password: str) -> Tuple[bool, str]:
    payload = {"email": email, "password": password}
    url = f"{API_BASE_URL}/auth/login"
    try:
        if requests:
            r = requests.post(url, json=payload, timeout=8)
            if r.status_code == 200:
                data = r.json()
                _save_tokens(data)
                return True, "Login OK"
            return False, f"Login fallido: {r.status_code} {r.text}"
        else:
            req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode())
                _save_tokens(data)
                return True, "Login OK"
    except Exception as e:
        return False, str(e)


def _auth_headers() -> dict:
    t = _load_tokens() or {}
    token = t.get("access_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def check_license(fingerprint: str) -> Tuple[bool, str, Optional[str]]:
    """Return (ok, message, expires_at)."""
    url = f"{API_BASE_URL}/license/check?fingerprint={fingerprint}"
    try:
        if requests:
            r = requests.get(url, headers=_auth_headers(), timeout=8)
            if r.status_code == 200:
                data = r.json()
                return data.get("valid", False), data.get("message", ""), data.get("expires_at")
            return False, f"Error: {r.status_code} {r.text}", None
        else:
            req = urllib.request.Request(url, headers=_auth_headers(), method="GET")
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode())
                return data.get("valid", False), data.get("message", ""), data.get("expires_at")
    except Exception as e:
        return False, str(e), None


def activate_license(fingerprint: str) -> Tuple[bool, str, Optional[str]]:
    url = f"{API_BASE_URL}/license/activate"
    payload = {"fingerprint": fingerprint}
    try:
        if requests:
            r = requests.post(url, json=payload, headers=_auth_headers(), timeout=10)
            if r.status_code == 200:
                data = r.json()
                return True, data.get("message", "OK"), data.get("expires_at")
            return False, f"Error: {r.status_code} {r.text}", None
        else:
            req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={**_auth_headers(), "Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                return True, data.get("message", "OK"), data.get("expires_at")
    except Exception as e:
        return False, str(e), None
