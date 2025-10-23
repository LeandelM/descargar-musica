import os
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
import jwt
from passlib.hash import pbkdf2_sha256 as pwd_hasher

# Intentar leer DEVICE_LIMIT desde el config.py del proyecto (raíz)
try:
    import sys as _sys
    _ROOT = os.path.dirname(os.path.dirname(__file__))
    if _ROOT not in _sys.path:
        _sys.path.insert(0, _ROOT)
    from config import DEVICE_LIMIT as CFG_DEVICE_LIMIT  # type: ignore
except Exception:
    CFG_DEVICE_LIMIT = None

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "data.db"))
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-secret-change-me")
JWT_ALG = "HS256"
ACCESS_MINUTES = int(os.environ.get("ACCESS_MINUTES", "120"))
LICENSE_DAYS = int(os.environ.get("LICENSE_DAYS", "365"))
# Número máximo de equipos por usuario (licencias activas por huella)
DEVICE_LIMIT = int(os.environ.get("DEVICE_LIMIT", str(CFG_DEVICE_LIMIT if CFG_DEVICE_LIMIT is not None else 1)))


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            name TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS licenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            fingerprint TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            UNIQUE(user_id, fingerprint)
        )
        """
    )
    conn.commit()
    conn.close()


def seed_default_user():
    email = os.environ.get("SEED_USER_EMAIL", "demo@example.com") 
    password = os.environ.get("SEED_USER_PASSWORD", "demo1234")
    name = os.environ.get("SEED_USER_NAME", "Demo")

    conn = get_db()
    try:
        cur = conn.execute("SELECT id FROM users WHERE email=?", (email,))
        if not cur.fetchone():
            conn.execute(
                "INSERT INTO users(email, password_hash, name) VALUES (?, ?, ?)",
                (email, pwd_hasher.hash(password), name),
            )
            conn.commit()
    finally:
        conn.close()


app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RegisterIn(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ActivateIn(BaseModel):
    fingerprint: str


def create_access_token(user_id: int, email: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "exp": datetime.utcnow() + timedelta(minutes=ACCESS_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


def current_user(req: Request):
    auth = req.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    token = auth.split(" ", 1)[1]
    try:
        data = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expirado")
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido")
    return data


@app.on_event("startup")
def _startup():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    init_db()
    seed_default_user()


@app.post("/auth/register")
def register(body: RegisterIn):
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users(email, password_hash, name) VALUES (?, ?, ?)",
            (body.email, pwd_hasher.hash(body.password), body.name),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(400, detail="Email ya registrado")
    finally:
        conn.close()
    return {"ok": True}


@app.post("/auth/login")
def login(body: LoginIn):
    conn = get_db()
    cur = conn.execute("SELECT id, email, password_hash FROM users WHERE email=?", (body.email,))
    row = cur.fetchone()
    conn.close()
    if not row or not pwd_hasher.verify(body.password, row["password_hash"]):
        raise HTTPException(401, detail="Credenciales inválidas")
    token = create_access_token(row["id"], row["email"])
    return {"access_token": token, "token_type": "bearer"}


@app.post("/license/activate")
def activate(body: ActivateIn, user=Depends(current_user)):
    user_id = user["sub"]
    expires = (datetime.utcnow() + timedelta(days=LICENSE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = get_db()
    try:
        cur = conn.execute("SELECT fingerprint FROM licenses WHERE user_id=?", (user_id,))
        rows = cur.fetchall()
        if rows:
            fps = {r["fingerprint"] for r in rows}
            if body.fingerprint not in fps:
                if len(fps) >= DEVICE_LIMIT:
                    raise HTTPException(409, detail=f"Límite de equipos alcanzado ({DEVICE_LIMIT}). Desactive primero.")

        conn.execute(
            "INSERT INTO licenses(user_id, fingerprint, expires_at) VALUES (?, ?, ?)",
            (user_id, body.fingerprint, expires),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.execute(
            "UPDATE licenses SET expires_at=? WHERE user_id=? AND fingerprint=?",
            (expires, user_id, body.fingerprint),
        )
        conn.commit()
    finally:
        conn.close()
    return {"message": "Activada", "expires_at": expires}


@app.get("/license/check")
def check(fingerprint: str, user=Depends(current_user)):
    user_id = user["sub"]
    conn = get_db()
    cur = conn.execute(
        "SELECT expires_at FROM licenses WHERE user_id=? AND fingerprint=?",
        (user_id, fingerprint),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return {"valid": False, "message": "Sin licencia para este equipo"}
    exp = row["expires_at"]
    try:
        # Parse ISO timestamps robustly and compare with timezone-aware now
        exp_dt = datetime.fromisoformat(str(exp).replace("Z", "+00:00"))
        now_utc = datetime.now(timezone.utc)
    except Exception:
        return {"valid": False, "message": "Licencia corrupta"}
    if now_utc > exp_dt:
        return {"valid": False, "message": "Licencia expirada", "expires_at": exp}
    return {"valid": True, "message": "Licencia válida", "expires_at": exp}
