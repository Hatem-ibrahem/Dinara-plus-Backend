from conftest import register, sql, token

A = "/api/v1/auth"


def test_startup_health_and_cors(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/v1/health").json()["data"]["database"] == "up"
    ok = client.options("/api/v1/listings", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    bad = client.options("/api/v1/listings", headers={"Origin": "http://evil.test", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def test_register_login_profile(client, sector):
    a = register(client, "factory", "مصنع الاختبار", sector["metals"])
    r = client.post(f"{A}/login", json={"email": a.email, "password": "password123"})
    assert r.status_code == 200 and r.json()["data"]["user"]["role"] == "factory"
    assert client.post(f"{A}/login", json={"email": a.email, "password": "wrong"}).status_code == 401
    assert client.get(f"{A}/me", headers=a.h).json()["data"]["organization"]["is_verified"] is False
    r = client.patch(f"{A}/me", headers=a.h, json={"full_name": "اسم جديد", "preferred_locale": "en"})
    assert r.json()["data"]["profile"]["full_name"] == "اسم جديد"


def test_password_flows(client):
    a = register(client, "oem", "صاحب منتج")
    assert client.post(f"{A}/refresh", json={"refresh_token": "r"}).status_code == 200
    assert client.post(f"{A}/forgot-password", json={"email": a.email}).status_code == 200
    assert client.post(f"{A}/resend-verification", json={"email": a.email}).status_code == 200
    t = a.h["Authorization"].split()[1]
    assert client.post(f"{A}/reset-password", json={"access_token": t, "new_password": "newpassword1"}).status_code == 200
    body = {"current_password": "password123", "new_password": "newpassword1"}
    assert client.post(f"{A}/change-password", headers=a.h, json=body).status_code == 200
    body["current_password"] = "nope"
    assert client.post(f"{A}/change-password", headers=a.h, json=body).status_code == 401
    assert client.post(f"{A}/logout", headers=a.h).status_code == 200


def test_register_validation_and_mass_assignment(client):
    base = {"account_type": "buyer", "company_name": "x", "contact_name": "y", "email": "v@example.com",
            "phone": "01000000000", "password": "password123", "governorate": "القاهرة", "accept_terms": True}
    for bad in ({"account_type": "admin"}, {"role": "admin"}, {"accept_terms": False}, {"password": "1"},
                {"email": "nope"}, {"account_type": "factory"}):
        r = client.post(f"{A}/register", json={**base, **bad})
        assert r.status_code == 422 and r.json()["success"] is False, bad


def test_jwt_rejected(client, world):
    uid = world.buyer.id
    for t in ("garbage", token(uid, exp=1), token(uid, aud="x"), token(uid, iss="http://other/auth/v1")):
        assert client.get(f"{A}/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401
    assert client.get(f"{A}/me").status_code == 401


def test_suspended_account_blocked(client):
    a = register(client, "buyer", "موقوف")
    sql("UPDATE profiles SET account_status='suspended' WHERE id=%s", (a.id,))
    assert client.get(f"{A}/me", headers=a.h).status_code == 403


def test_admin_only(client, world):
    assert client.get("/api/v1/admin/overview").status_code == 401
    assert client.get("/api/v1/admin/overview", headers=world.buyer.h).status_code == 403
    assert client.get("/api/v1/admin/overview", headers=world.admin.h).status_code == 200
