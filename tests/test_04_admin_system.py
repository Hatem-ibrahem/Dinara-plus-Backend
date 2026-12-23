import httpx
import psycopg
import pytest
from conftest import HITS, PDF, TEST_URL, register, sql, upload
from app.core.errors import AppError
from app.db.base import Base
from app.main import app
from app.services.supabase import Supabase

API = "/api/v1"


def test_verification_and_admin(client, world):
    a, f = world.admin, world.fresh
    doc = upload(client, f, "verification", "r.pdf", PDF)
    v = client.post(f"{API}/organizations/me/verification", headers=f.h, json={"document_asset_ids": [doc]}).json()["data"]
    assert client.post(f"{API}/organizations/me/verification", headers=f.h, json={"document_asset_ids": [doc]}).status_code == 409
    assert client.get(f"{API}/organizations/me/verification", headers=f.h).status_code == 200
    assert client.delete(f"{API}/files/{doc}", headers=f.h).status_code == 409
    assert client.get(f"{API}/admin/verifications", headers=a.h).json()["meta"]["total"] == 1
    url = f"{API}/admin/verifications/{v['id']}/approve"
    assert client.post(url, headers=f.h, json={}).status_code == 403
    assert client.post(url, headers=a.h, json={}).status_code == 200
    assert client.post(url, headers=a.h, json={}).status_code == 409
    assert client.get(f"{API}/factories/{f.org}").json()["data"]["is_verified"] is True

    assert client.get(f"{API}/admin/users", headers=a.h, params={"role": "buyer"}).status_code == 200
    u = register(client, "buyer", "u")
    assert client.patch(f"{API}/admin/users/{u.id}", headers=a.h, json={"account_status": "suspended"}).status_code == 200
    assert client.patch(f"{API}/admin/users/{a.id}", headers=a.h, json={"role": "buyer"}).status_code == 403
    assert client.get(f"{API}/admin/organizations", headers=a.h).status_code == 200
    assert client.patch(f"{API}/admin/organizations/{f.org}", headers=a.h, json={"is_featured": True}).status_code == 200
    for kind in ("listings", "scrap", "rfqs", "oem", "orders", "support", "activity"):
        assert client.get(f"{API}/admin/content/{kind}", headers=a.h).status_code == 200, kind
    lid = sql("SELECT id FROM listings LIMIT 1")[0][0]
    assert client.post(f"{API}/admin/content/listings/{lid}/deactivate", headers=a.h).status_code == 200
    assert client.post(f"{API}/admin/notifications", headers=a.h, json={"title_ar": "إعلان"}).json()["data"]["recipients"] > 3
    csv = client.get(f"{API}/admin/reports/export", headers=a.h)
    assert csv.headers["content-type"].startswith("text/csv") and "users" in csv.text


def test_notifications_and_support(client, world):
    h = world.buyer.h
    n = client.get(f"{API}/notifications", headers=h, params={"unread_only": True}).json()["data"][0]
    assert client.post(f"{API}/notifications/{n['id']}/read", headers=world.f1.h).status_code == 404
    assert client.post(f"{API}/notifications/{n['id']}/read", headers=h).status_code == 200
    assert client.post(f"{API}/notifications/read-all", headers=h).status_code == 200
    assert client.get(f"{API}/notifications/unread-count", headers=h).json()["data"]["count"] == 0
    r = client.post(f"{API}/support", json={"topic": "sales", "name": "x", "email": "s@example.com", "message": "hi"})
    assert r.status_code == 201


def test_rate_limit(client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "RATE_LIMIT_ENABLED", True)
    codes = [client.post(f"{API}/auth/forgot-password", json={"email": "r@example.com"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_models_match_database():
    for name, table in Base.metadata.tables.items():
        cols = {r[0] for r in sql("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=%s", (name,))}
        assert cols == {c.name for c in table.columns}, name


def as_authenticated(uid, statement, params=()):
    """Run SQL the way PostgREST would, so RLS applies."""
    with psycopg.connect(TEST_URL) as c:
        c.execute("DO $$ BEGIN CREATE ROLE authenticated; EXCEPTION WHEN duplicate_object THEN NULL; END $$")
        c.execute("GRANT USAGE ON SCHEMA public, auth TO authenticated")
        c.execute("GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO authenticated")
        c.execute("SELECT set_config('request.jwt.claim.sub', %s, true)", (str(uid),))
        c.execute("SET LOCAL ROLE authenticated")
        c.execute(statement, params)
        c.commit()


def test_rls_privilege_escalation_blocked(client, world):
    import json, uuid
    uid = uuid.uuid4()
    sql("INSERT INTO auth.users (id,email,raw_user_meta_data) VALUES (%s,%s,%s)", (uid, f"{uid}@x.com", json.dumps({"role": "admin"})))
    assert sql("SELECT role::text FROM profiles WHERE id=%s", (uid,))[0][0] == "buyer"
    as_authenticated(uid, "UPDATE profiles SET role='admin' WHERE id=%s", (uid,))
    assert sql("SELECT role::text FROM profiles WHERE id=%s", (uid,))[0][0] == "buyer"
    a = register(client, "buyer", "esc")
    as_authenticated(a.id, "UPDATE organizations SET is_verified=true WHERE id=%s", (a.org,))
    assert sql("SELECT is_verified FROM organizations WHERE id=%s", (a.org,))[0][0] is False


def test_supabase_client_requests():
    seen = []

    def handler(req):
        seen.append((req.method, req.url.path, req.headers["apikey"]))
        if req.url.path.endswith("/token"):
            return httpx.Response(400, json={"error_code": "invalid_credentials"})
        if "upload/sign" in req.url.path:
            return httpx.Response(200, json={"url": "/object/upload/sign/b/p?token=t"})
        if "/object/sign/" in req.url.path:
            return httpx.Response(200, json={"signedURL": "/object/sign/b/p?token=t"})
        return httpx.Response(206, content=b"%PDF-", headers={"content-range": "bytes 0-4/999"})

    sb = Supabase(httpx.MockTransport(handler))
    with pytest.raises(AppError) as e:
        sb.sign_in("a@b.co", "x")
    assert e.value.status == 401
    assert sb.signed_upload_url("b", "p") == "http://sb.test/storage/v1/object/upload/sign/b/p?token=t"
    assert sb.signed_url("b", "p").startswith("http://sb.test/storage/v1/object/sign/")
    assert sb.inspect("b", "p") == (999, b"%PDF-")
    assert [s[2] for s in seen] == ["anon", "service", "service", "service"]


def test_zz_every_route_was_exercised():
    wanted = {(m.upper(), p) for p, ops in app.openapi()["paths"].items() for m in ops}
    assert not wanted - HITS, sorted(wanted - HITS)
