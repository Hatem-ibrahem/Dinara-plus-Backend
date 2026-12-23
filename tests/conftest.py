import json
import os
import subprocess
import time
import uuid
from pathlib import Path

import jwt
import psycopg
import pytest

ROOT = Path(__file__).resolve().parent.parent
ADMIN_URL = os.environ.get("TEST_ADMIN_URL", "postgresql://postgres:pg@localhost/postgres")
TEST_URL = ADMIN_URL.rsplit("/", 1)[0] + "/dinara_test"
SECRET = "test-secret-only-for-tests-0123456789abcdef"
os.environ.update(DATABASE_URL=TEST_URL, SUPABASE_URL="http://sb.test", SUPABASE_ANON_KEY="anon",
                  SUPABASE_SERVICE_ROLE_KEY="service", SUPABASE_JWT_SECRET=SECRET, RATE_LIMIT_ENABLED="false",
                  ALLOWED_ORIGINS="http://localhost:3000")

from fastapi.testclient import TestClient  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from app.main import app  # noqa: E402
from app.services.supabase import get_supabase  # noqa: E402


def sql(query, params=None):
    with psycopg.connect(TEST_URL, autocommit=True) as c:
        cur = c.execute(query, params)
        return cur.fetchall() if cur.description else []


def token(uid, **over):
    claims = {"sub": str(uid), "aud": "authenticated", "iss": "http://sb.test/auth/v1", "exp": int(time.time()) + 3600}
    claims.update(over)
    return jwt.encode(claims, SECRET, algorithm="HS256")


class FakeSupabase:
    """Stands in for GoTrue/Storage; auth users are real rows so the DB trigger runs."""
    def __init__(self):
        self.passwords, self.objects, self.calls = {}, {}, []

    def sign_up(self, email, password, metadata):
        if email in self.passwords:
            raise AppError(409, "exists", "conflict")
        uid = uuid.uuid4()
        sql("INSERT INTO auth.users (id,email,raw_user_meta_data) VALUES (%s,%s,%s)", (uid, email, json.dumps(metadata)))
        self.passwords[email] = (password, uid)
        return {"access_token": token(uid), "refresh_token": "r", "expires_in": 3600, "token_type": "bearer",
                "user": {"id": str(uid), "identities": [{}]}}

    def sign_in(self, email, password):
        if email not in self.passwords or self.passwords[email][0] != password:
            raise AppError(401, "بيانات الدخول غير صحيحة", "invalid_credentials")
        return {"access_token": token(self.passwords[email][1]), "refresh_token": "r", "expires_in": 3600, "token_type": "bearer"}

    def refresh(self, rt):
        return {"access_token": "new", "refresh_token": "r2", "expires_in": 3600, "token_type": "bearer"}

    def __getattr__(self, name):
        if name in ("logout", "recover", "resend", "update_password", "delete_user"):
            return lambda *a: self.calls.append((name, a))
        raise AttributeError(name)

    def signed_upload_url(self, b, p):
        return f"http://sb.test/upload/{b}/{p}"

    def upload(self, b, p, data, mime):
        self.objects[(b, p)] = data

    def inspect(self, b, p):
        data = self.objects[(b, p)]
        return len(data), data[:16]

    def remove(self, b, p):
        self.objects.pop((b, p), None)

    def signed_url(self, b, p, e=300):
        return f"http://sb.test/signed/{b}/{p}"

    def public_url(self, b, p):
        return f"http://sb.test/public/{b}/{p}"


EXAMPLES, HITS = {}, set()


class Client(TestClient):
    def request(self, method, url, *a, **kw):
        r = super().request(method, url, *a, **kw)
        route = _match(method, str(url).split("?")[0])
        if route:
            HITS.add((method, route))
            if r.status_code < 300 and r.headers.get("content-type", "").startswith("application/json"):
                EXAMPLES.setdefault(f"{method} {route}", r.json())
        return r


def _match(method, path):
    import re
    hits = [p for p, ops in app.openapi()["paths"].items()
            if method.lower() in ops and re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", p), path)]
    return min(hits, key=lambda p: p.count("{")) if hits else None


@pytest.fixture(scope="session", autouse=True)
def database():
    with psycopg.connect(ADMIN_URL, autocommit=True) as c:
        c.execute("DROP DATABASE IF EXISTS dinara_test WITH (FORCE)")
        c.execute("CREATE DATABASE dinara_test")
    sql((ROOT / "tests" / "supabase_stubs.sql").read_text())
    subprocess.run(["alembic", "upgrade", "head"], cwd=ROOT, check=True, env=os.environ.copy())
    yield
    (ROOT / "tests" / "_examples.json").write_text(json.dumps(EXAMPLES, ensure_ascii=False, indent=1))


@pytest.fixture(scope="session")
def fake():
    return FakeSupabase()


@pytest.fixture(scope="session")
def client(database, fake):
    app.dependency_overrides[get_supabase] = lambda: fake
    with Client(app, raise_server_exceptions=False) as c:
        yield c


class Actor:
    def __init__(self, data, email):
        self.id, self.org, self.email = data["user_id"], data["organization_id"], email
        self.h = {"Authorization": f"Bearer {data['session']['access_token']}"}


@pytest.fixture(scope="session")
def sector(client):
    return {s["slug"]: s["id"] for s in client.get("/api/v1/sectors").json()["data"]}


def register(client, kind, name, sector_id=None):
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    body = {"account_type": kind, "company_name": name, "contact_name": "Tester", "email": email, "phone": "01000000000",
            "password": "password123", "governorate": "الشرقية", "accept_terms": True}
    if kind == "factory":
        body.update(industrial_registry="IND-1", sector_id=sector_id)
    r = client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 201, r.text
    return Actor(r.json()["data"], email)


@pytest.fixture(scope="session")
def world(client, sector):
    """admin, buyer, two verified factories and an unverified one."""
    buyer = register(client, "buyer", "المشتري")
    f1 = register(client, "factory", "مصنع النيل", sector["plastics"])
    f2 = register(client, "factory", "مصنع الدلتا", sector["plastics"])
    fresh = register(client, "factory", "مصنع جديد", sector["plastics"])
    admin = register(client, "buyer", "الإدارة")
    sql("UPDATE profiles SET role='admin' WHERE id=%s", (admin.id,))
    sql("UPDATE organizations SET is_verified=true WHERE id IN (%s,%s)", (f1.org, f2.org))
    return type("World", (), dict(buyer=buyer, f1=f1, f2=f2, fresh=fresh, admin=admin, sector=sector))


PDF = b"%PDF-1.4\n" + b"x" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 100


def upload(client, actor, purpose, name, data):
    r = client.post("/api/v1/files", headers=actor.h, data={"purpose": purpose}, files={"file": (name, data)})
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]
