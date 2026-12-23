from datetime import date, timedelta
from conftest import PDF, PNG, sql, upload

API = "/api/v1"


def test_factory_profile_and_directory(client, world):
    f = world.f1
    cover = upload(client, f, "catalog_image", "c.png", PNG)
    r = client.patch(f"{API}/organizations/me", headers=f.h, json={
        "industrial_zone": "العاشر من رمضان", "about_ar": "حقن ونفخ بلاستيك HDPE", "iso_certifications": ["ISO 9001"],
        "cover_asset_id": cover, "activities": [{"title": "OEM", "description": "قوالب"}]})
    assert r.status_code == 200, r.text
    assert client.patch(f"{API}/organizations/me", headers=f.h, json={"is_verified": True}).status_code == 422
    m = client.post(f"{API}/organizations/me/machines", headers=f.h,
                    json={"name_ar": "ماكينة حقن بلاستيك", "machine_type": "injection"}).json()["data"]
    assert client.put(f"{API}/organizations/me/machines/{m['id']}", headers=f.h,
                      json={"name_ar": "ماكينة حقن", "machine_type": "injection", "quantity": 2}).status_code == 200
    assert client.put(f"{API}/organizations/me/machines/{m['id']}", headers=world.f2.h,
                      json={"name_ar": "x", "machine_type": "x"}).status_code == 403
    extra = client.post(f"{API}/organizations/me/machines", headers=f.h, json={"name_ar": "مؤقتة", "machine_type": "x"}).json()["data"]
    assert client.delete(f"{API}/organizations/me/machines/{extra['id']}", headers=f.h).status_code == 200
    assert client.get(f"{API}/organizations/me", headers=f.h).json()["data"]["machines"][0]["quantity"] == 2
    rows = client.get(f"{API}/factories", params={"sector": "plastics", "zone": "العاشر من رمضان"}).json()
    assert rows["meta"]["total"] == 1 and "commercial_registry" not in rows["data"][0]
    assert client.get(f"{API}/factories/{f.org}").json()["data"]["cover_url"]
    assert client.get(f"{API}/factories/{world.buyer.org}").status_code == 404
    assert client.get(f"{API}/filters").status_code == 200
    assert client.get(f"{API}/stats").json()["data"]["verified_factories"] == 2
    assert client.post(f"{API}/organizations", headers=f.h, json={"org_type": "buyer", "name_ar": "x", "governorate": "x"}).status_code == 409
    sql("DELETE FROM organizations WHERE owner_user_id=%s", (world.admin.id,))
    assert client.post(f"{API}/organizations", headers=world.admin.h,
                       json={"org_type": "buyer", "name_ar": "الإدارة", "governorate": "القاهرة"}).status_code == 201


def test_listings(client, world):
    f = world.f1
    body = {"sector_id": world.sector["plastics"], "title_ar": "جركن HDPE 20 لتر", "unit": "قطعة", "moq": 500,
            "indicative_price": 85, "sale_mode": "all", "technical_specs": {"السعة": "20 لتر"}}
    assert client.post(f"{API}/listings", headers=world.buyer.h, json=body).status_code == 403
    assert client.post(f"{API}/listings", headers=f.h, json={**body, "moq": -1}).status_code == 422
    l = client.post(f"{API}/listings", headers=f.h, json=body).json()["data"]
    url = f"{API}/listings/{l['id']}"
    assert client.patch(url, headers=world.f2.h, json={"title_ar": "x"}).status_code == 403
    assert client.patch(url, headers=f.h, json={"title_ar": None}).status_code == 422
    assert client.patch(url, headers=f.h, json={"indicative_price": 80}).json()["data"]["indicative_price"] == 80
    tiers = [{"min_qty": 500, "max_qty": 1999, "unit_price": 85}, {"min_qty": 2000, "is_quote_required": True}]
    assert client.put(f"{url}/price-tiers", headers=f.h, json=tiers).status_code == 200
    assert client.put(f"{url}/price-tiers", headers=f.h, json=[tiers[0], tiers[0]]).status_code == 400
    img = upload(client, f, "catalog_image", "p.png", PNG)
    media = client.post(f"{url}/media", headers=f.h, json={"asset_id": img, "is_primary": True}).json()["data"]
    assert client.get(url).json()["data"]["image_url"]
    assert client.delete(f"{url}/media/{media['id']}", headers=f.h).status_code == 200
    r = client.get(f"{API}/listings", params={"q": "HDPE", "sector": "plastics", "verified": True, "max_moq": 1000,
                                              "sort": "relevance", "sale_mode": "b2b_only", "page_size": 1}).json()
    assert r["meta"]["total"] == 1
    assert client.get(f"{API}/listings", params={"q": "%"}).json()["meta"]["total"] == 0
    assert client.get(f"{API}/listings", params={"sort": "drop table"}).status_code == 422
    assert client.get(f"{API}/listings/mine", headers=f.h).json()["meta"]["total"] == 1
    assert client.get(f"{url}/similar").status_code == 200
    l2 = client.post(f"{API}/listings", headers=f.h, json={**body, "title_ar": "مؤقت"}).json()["data"]
    assert client.delete(f"{API}/listings/{l2['id']}", headers=f.h).status_code == 200
    assert client.get(f"{API}/listings/{l2['id']}").status_code == 404


def test_files(client, world, fake):
    b, h = world.buyer, world.buyer.h
    bad = client.post(f"{API}/files", headers=h, data={"purpose": "rfq_attachment"}, files={"file": ("a.pdf", b"MZ evil")})
    assert bad.status_code == 400
    assert client.post(f"{API}/files", headers=h, data={"purpose": "rfq_attachment"}, files={"file": ("a.exe", PDF)}).status_code == 400
    big = client.post(f"{API}/files", headers=h, data={"purpose": "rfq_attachment"},
                      files={"file": ("a.pdf", b"%PDF-" + b"0" * (4 * 1024 * 1024))})
    assert big.status_code == 413
    u = client.post(f"{API}/files/upload-url", headers=h, json={"filename": "d.pdf", "size": 100, "purpose": "rfq_attachment"}).json()["data"]
    fake.objects[("private-docs", u["object_path"])] = PDF
    body = {"object_path": u["object_path"], "filename": "d.pdf", "purpose": "rfq_attachment"}
    assert client.post(f"{API}/files/complete", headers=world.f1.h, json=body).status_code == 403
    a = client.post(f"{API}/files/complete", headers=h, json=body).json()["data"]
    assert client.post(f"{API}/files/complete", headers=h, json=body).status_code == 409
    assert client.get(f"{API}/files/{a['id']}/url", headers=h).json()["data"]["expires_in"] == 300
    assert client.get(f"{API}/files/{a['id']}/url", headers=world.f1.h).status_code == 404
    assert client.get(f"{API}/files/{a['id']}/url").status_code == 404
    assert client.delete(f"{API}/files/{a['id']}", headers=world.f1.h).status_code == 404
    assert client.delete(f"{API}/files/{a['id']}", headers=h).status_code == 200


def test_capacity_and_scrap(client, world):
    f, b = world.f1, world.buyer
    start, end = date.today() + timedelta(1), date.today() + timedelta(30)
    cap = {"sector_id": world.sector["plastics"], "line_name_ar": "خط حقن", "machine_summary_ar": "حقن 350 طن",
           "capacity_value": 120, "capacity_unit": "ساعة/أسبوع", "available_from": str(start), "available_to": str(end)}
    c = client.post(f"{API}/capacities", headers=f.h, json=cap).json()["data"]
    assert client.patch(f"{API}/capacities/{c['id']}", headers=f.h, json={"capacity_value": 100}).status_code == 200
    assert client.patch(f"{API}/capacities/{c['id']}", headers=world.f2.h, json={"capacity_value": 1}).status_code == 403
    assert client.get(f"{API}/capacities", params={"sector": "plastics", "machine": "350", "available_on": str(start)}).json()["meta"]["total"] == 1
    assert client.get(f"{API}/capacities/stats").json()["data"]["lines"] == 1
    bk = {"requested_hours_or_qty": 50, "start_date": str(start), "end_date": str(end)}
    assert client.post(f"{API}/capacities/{c['id']}/bookings", headers=f.h, json=bk).status_code == 403
    booking = client.post(f"{API}/capacities/{c['id']}/bookings", headers=b.h, json=bk).json()["data"]
    assert client.patch(f"{API}/bookings/{booking['id']}", headers=b.h, json={"status": "accepted"}).status_code == 403
    assert client.patch(f"{API}/bookings/{booking['id']}", headers=f.h, json={"status": "accepted"}).status_code == 200
    assert client.get(f"{API}/bookings", headers=f.h, params={"direction": "incoming"}).json()["meta"]["total"] == 1
    temp = client.post(f"{API}/capacities", headers=f.h, json=cap).json()["data"]
    assert client.delete(f"{API}/capacities/{temp['id']}", headers=f.h).status_code == 200

    s = client.post(f"{API}/scrap", headers=f.h, json={"waste_category": "plastic", "title_ar": "هالك HDPE", "specs_ar": "مجروش",
                                                       "available_qty": 8, "price_per_unit": 29500, "governorate": "الجيزة"}).json()["data"]
    assert client.patch(f"{API}/scrap/{s['id']}", headers=f.h, json={"price_per_unit": None}).status_code == 400
    assert client.patch(f"{API}/scrap/{s['id']}", headers=f.h, json={"title_ar": "هالك"}).status_code == 200
    assert client.get(f"{API}/scrap", params={"category": "plastic", "max_price": 30000}).json()["meta"]["total"] == 1
    assert client.post(f"{API}/scrap/{s['id']}/orders", headers=b.h, json={"quantity": 9}).status_code == 400
    o = client.post(f"{API}/scrap/{s['id']}/orders", headers=b.h, json={"quantity": 8}).json()["data"]
    assert client.patch(f"{API}/scrap-orders/{o['id']}", headers=b.h, json={"status": "accepted"}).status_code == 403
    assert client.patch(f"{API}/scrap-orders/{o['id']}", headers=f.h, json={"status": "accepted"}).status_code == 200
    assert client.get(f"{API}/scrap").json()["meta"]["total"] == 0  # sold out
    assert client.get(f"{API}/scrap-orders", headers=f.h, params={"direction": "incoming"}).json()["meta"]["total"] == 1
    temp = client.post(f"{API}/scrap", headers=f.h, json={"waste_category": "wood", "title_ar": "نشارة", "specs_ar": "x",
                                                          "available_qty": 1, "is_negotiable": True, "governorate": "x"}).json()["data"]
    assert client.delete(f"{API}/scrap/{temp['id']}", headers=f.h).status_code == 200
