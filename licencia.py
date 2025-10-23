import json
import os
import sys
import hashlib
import datetime as _dt

try:
    import winreg  # Windows only, used for MachineGuid
except Exception:
    winreg = None


# Public key for Ed25519 verification.
# Replace with your own hex public key when you start issuing licenses.
PUBLIC_KEY_HEX = None  # e.g.: "5f8c..."


def _machine_guid_windows():
    if not winreg:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as k:
            v, _ = winreg.QueryValueEx(k, "MachineGuid")
            return str(v)
    except Exception:
        return None


def get_machine_fingerprint() -> str:
    """Build a stable hardware fingerprint (Windows-focused)."""
    parts = []
    mg = _machine_guid_windows()
    if mg:
        parts.append(f"MG:{mg}")

    # Fallback mix: hostname + user + cwd + python version + MAC
    try:
        import uuid, platform, getpass
        mac = uuid.getnode()
        parts.append(f"HN:{platform.node()}")
        parts.append(f"OS:{platform.platform()}")
        parts.append(f"PY:{platform.python_version()}")
        parts.append(f"US:{getpass.getuser()}")
        parts.append(f"MC:{mac}")
    except Exception:
        pass

    h = hashlib.sha256("|".join(map(str, parts)).encode("utf-8")).hexdigest()
    return h


def _load_public_key():
    """Try to load Ed25519 public key.
    Priority: embedded PUBLIC_KEY_HEX -> file 'licencia_pubkey.txt' -> None
    """
    if PUBLIC_KEY_HEX and isinstance(PUBLIC_KEY_HEX, str) and len(PUBLIC_KEY_HEX) >= 64:
        return bytes.fromhex(PUBLIC_KEY_HEX)
    # Optional external file to ease testing
    path = os.path.join(os.path.dirname(__file__), "licencia_pubkey.txt")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return bytes.fromhex(f.read().strip())
        except Exception:
            return None
    return None


def verify_license(license_path: str = None):
    """Verify license signature, expiration and fingerprint.

    Returns: (ok: bool, msg: str)
    """
    try:
        from nacl.signing import VerifyKey  # type: ignore
        from nacl.exceptions import BadSignatureError  # type: ignore
    except Exception:
        return False, "Falta dependencia 'pynacl'. Instala con: python -m pip install pynacl"

    pub = _load_public_key()
    if not pub:
        return False, "No se encontró clave pública. Coloca 'licencia_pubkey.txt' con la clave hex o fija PUBLIC_KEY_HEX."

    if not license_path:
        license_path = os.path.join(os.path.dirname(__file__), "license.json")
    if not os.path.exists(license_path):
        return False, "No se encontró 'license.json'"

    try:
        with open(license_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        return False, f"No se pudo leer license.json: {e}"

    sig_hex = data.get("sig")
    payload = {k: v for k, v in data.items() if k != "sig"}
    if not sig_hex:
        return False, "Licencia inválida: falta firma"

    try:
        payload_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        sig = bytes.fromhex(sig_hex)
        VerifyKey(pub).verify(payload_bytes, sig)
    except BadSignatureError:
        return False, "Firma inválida"
    except Exception as e:
        return False, f"Error al verificar firma: {e}"

    # Check fingerprint
    fp = payload.get("fingerprint")
    if not fp:
        return False, "Licencia inválida: falta 'fingerprint'"
    if fp != get_machine_fingerprint():
        return False, "La licencia no corresponde a este equipo"

    # Check expiration
    exp = payload.get("expires_at")
    if not exp:
        return False, "Licencia inválida: falta 'expires_at'"
    try:
        # Accept YYYY-MM-DD or full ISO
        if len(exp) == 10:
            exp_dt = _dt.datetime.strptime(exp, "%Y-%m-%d")
        else:
            exp_dt = _dt.datetime.fromisoformat(exp)
    except Exception:
        return False, "Fecha de expiración inválida"

    if _dt.datetime.utcnow() > exp_dt:
        return False, "Licencia expirada"

    owner = payload.get("owner", "(sin owner)")
    return True, f"Licencia válida para: {owner}. Expira: {exp}"


def print_fingerprint():
    print(get_machine_fingerprint())


if __name__ == "__main__":
    ok, msg = verify_license()
    print("OK" if ok else "INVALIDA", "-", msg)

