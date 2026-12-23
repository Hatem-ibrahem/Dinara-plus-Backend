from datetime import date, timedelta
from conftest import PDF, upload

API = "/api/v1"
later = str(date.today() + timedelta(30))


def test_rfq_quote_order_flow(client, world):
    b, f1, f2 = world.buyer, world.f1, world.f2
    att = upload(client, b, "rfq_attachment", "d.pdf", PDF)
    base = {"title_ar": "عبوات 20 لتر", "sector_id": world.sector["plastics"], "quantity": 5000, "unit": "قطعة"}
    draft = client.post(f"{API}/rfqs", headers=b.h, json={**base, "status": "draft"}).json()["data"]
    assert client.post(f"{API}/rfqs/{draft['id']}/submit", headers=b.h).status_code == 400
    assert client.post(f"{API}/rfqs", headers=f1.h, json={**base, "attachment_asset_ids": [att], "status": "draft"}).status_code == 403
    r = client.patch(f"{API}/rfqs/{draft['id']}", headers=b.h, json={
        "specs_ar": "HDPE", "delivery_governorate": "الشرقية", "expected_delivery_date": later, "attachment_asset_ids": [att]})
    assert r.status_code == 200, r.text
    assert client.post(f"{API}/rfqs/{draft['id']}/submit", headers=b.h).status_code == 200
    rid = draft["id"]
    assert client.get(f"{API}/rfqs", headers=b.h).json()["meta"]["total"] == 1
    assert client.get(f"{API}/rfqs", headers=f1.h, params={"scope": "open"}).json()["meta"]["total"] == 1
    assert client.get(f"{API}/rfqs/{rid}", headers=world.fresh.h).json()["data"]["specs_ar"] is None  # NDA
    assert client.get(f"{API}/files/{att}/url", headers=f1.h).status_code == 200
    assert client.get(f"{API}/files/{att}/url", headers=world.fresh.h).status_code == 404
    q = {"unit_price": 42.5, "available_qty": 5000, "lead_time_days": 10, "payment_terms": "net30"}
    assert client.post(f"{API}/rfqs/{rid}/quotes", headers=world.fresh.h, json=q).status_code == 403
    assert client.post(f"{API}/rfqs/{rid}/quotes", headers=f1.h, json={**q, "total_price": 1}).status_code == 422
    q1 = client.post(f"{API}/rfqs/{rid}/quotes", headers=f1.h, json=q).json()["data"]
    q2 = client.post(f"{API}/rfqs/{rid}/quotes", headers=f2.h, json={**q, "unit_price": 47, "payment_terms": "cash"}).json()["data"]
    assert q1["total_price"] == 212500
    seen = client.get(f"{API}/rfqs/{rid}/quotes", headers=b.h).json()
    assert seen["meta"]["count"] == 2 and seen["meta"]["best_unit_price"] == 42.5 and seen["data"][0]["is_best_value"]
    assert len(client.get(f"{API}/rfqs/{rid}/quotes", headers=b.h, params={"payment_terms": "cash"}).json()["data"]) == 1
    assert len(client.get(f"{API}/rfqs/{rid}/quotes", headers=f2.h).json()["data"]) == 1
    assert client.get(f"{API}/quotes", headers=b.h).json()["meta"]["total"] == 2
    assert client.get(f"{API}/quotes", headers=f1.h, params={"direction": "sent"}).json()["meta"]["total"] == 1
    assert client.post(f"{API}/quotes/{q1['id']}/accept", headers=f2.h).status_code == 403
    thread = client.post(f"{API}/quotes/{q1['id']}/negotiate", headers=b.h).json()["data"]["thread_id"]
    assert client.get(f"{API}/threads/{thread}", headers=b.h).json()["data"]["status"] == "preliminary_agreement"
    order = client.post(f"{API}/quotes/{q1['id']}/accept", headers=b.h).json()["data"]
    assert order["total_amount"] == 212500
    assert client.post(f"{API}/quotes/{q2['id']}/accept", headers=b.h).status_code == 409
    assert client.post(f"{API}/threads/{thread}/purchase-order", headers=b.h).status_code == 409  # no double order

    oid = order["id"]
    st = f"{API}/orders/{oid}/status"
    assert client.patch(st, headers=b.h, json={"status": "in_production"}).status_code == 403
    for s in ("in_production", "quality_check", "awaiting_shipment", "shipped"):
        assert client.patch(st, headers=f1.h, json={"status": s}).status_code == 200
    assert client.patch(st, headers=b.h, json={"status": "delivered"}).status_code == 200
    assert client.get(f"{API}/orders", headers=b.h).json()["meta"]["total"] == 1
    assert client.get(f"{API}/orders/{oid}", headers=f2.h).status_code == 404
    assert client.get(f"{API}/orders/{oid}", headers=f1.h).status_code == 200
    d = client.get(f"{API}/dashboard", headers=b.h).json()["data"]
    assert d["completion_percent"] == 100 and d["rfqs_sent"] == 1
    other = client.post(f"{API}/rfqs", headers=b.h, json={**base, "status": "draft"}).json()["data"]
    assert client.post(f"{API}/rfqs/{other['id']}/cancel", headers=b.h).status_code == 200


def test_reject_quote(client, world):
    b = world.buyer
    r = client.post(f"{API}/rfqs", headers=b.h, json={
        "title_ar": "x", "sector_id": world.sector["plastics"], "quantity": 10, "unit": "طن", "specs_ar": "s",
        "delivery_governorate": "x", "expected_delivery_date": later}).json()["data"]
    q = client.post(f"{API}/rfqs/{r['id']}/quotes", headers=world.f1.h,
                    json={"unit_price": 1, "available_qty": 10, "lead_time_days": 1, "payment_terms": "cash"}).json()["data"]
    assert client.post(f"{API}/quotes/{q['id']}/reject", headers=b.h).status_code == 200


def test_messaging_agreement(client, world):
    b, f2 = world.buyer, world.f2
    t = client.post(f"{API}/threads", headers=b.h, json={"organization_id": f2.org, "subject_ar": "ألواح", "message": "مرحبا"}).json()["data"]
    url = f"{API}/threads/{t['id']}"
    assert client.get(url, headers=world.f1.h).status_code == 404
    assert client.get(f"{API}/threads", headers=f2.h, params={"tab": "unread", "q": "ألواح"}).json()["meta"]["total"] == 1
    assert client.get(url, headers=f2.h).status_code == 200
    assert client.get(f"{API}/threads", headers=f2.h, params={"tab": "unread", "q": "ألواح"}).json()["meta"]["total"] == 0
    att = upload(client, f2, "message_attachment", "q.pdf", PDF)
    assert client.post(f"{url}/messages", headers=f2.h, json={"body": "العرض", "attachment_asset_ids": [att]}).status_code == 201
    assert client.get(f"{API}/files/{att}/url", headers=b.h).status_code == 200
    assert client.get(f"{API}/files/{att}/url", headers=world.f1.h).status_code == 404
    terms = {"agreed_amount": 142500, "agreed_qty": 50, "agreed_unit": "طن", "agreed_lead_time_days": 10, "payment_terms": "30/70"}
    assert client.put(f"{url}/agreement", headers=b.h, json=terms).json()["data"]["status"] == "negotiating"
    assert client.post(f"{url}/purchase-order", headers=b.h).status_code == 409  # buyer can't approve own terms
    assert client.post(f"{url}/agreement/confirm", headers=b.h).status_code == 403
    assert client.post(f"{url}/agreement/confirm", headers=f2.h).status_code == 200
    assert client.post(f"{url}/purchase-order", headers=f2.h).status_code == 403
    assert client.post(f"{url}/purchase-order", headers=b.h).status_code == 201
    t2 = client.post(f"{API}/threads", headers=b.h, json={"organization_id": f2.org, "subject_ar": "آخر", "message": "x"}).json()["data"]
    assert client.post(f"{API}/threads/{t2['id']}/close", headers=b.h).status_code == 200
    assert client.post(f"{API}/threads/{t2['id']}/messages", headers=b.h, json={"body": "x"}).status_code == 409


def test_oem(client, world):
    b = world.buyer
    body = {"product_name_ar": "عبوة خاصة", "sector_id": world.sector["plastics"], "technical_specs_ar": "حقن بلاستيك HDPE",
            "quantity": 5000, "expected_delivery_date": later, "required_materials_ar": "بلاستيك HDPE"}
    r = client.post(f"{API}/oem-requests", headers=b.h, json=body).json()["data"]
    assert r["matches_count"] == 2  # unverified factory excluded
    url = f"{API}/oem-requests/{r['id']}"
    m = client.get(f"{url}/matches", headers=b.h).json()["data"]
    assert m[0]["factory"]["id"] == world.f1.org and m[0]["match_score"] > m[1]["match_score"]
    assert client.get(url, headers=world.f1.h).status_code == 404
    assert client.get(url, headers=b.h).status_code == 200
    assert client.get(f"{API}/oem-requests", headers=b.h).json()["meta"]["total"] == 1
    assert client.patch(url, headers=b.h, json={"quantity": 6000}).status_code == 200
    assert client.post(f"{url}/matches/refresh", headers=b.h).status_code == 200
    q = client.post(f"{url}/matches/{world.f1.org}/request-quote", headers=b.h)
    assert q.status_code == 201
    assert client.post(f"{url}/matches/{world.fresh.org}/request-quote", headers=b.h).status_code == 404


def test_no_purchase_order_from_stale_or_rejected_quote(client, world):
    b, f1 = world.buyer, world.f1
    r = client.post(f"{API}/rfqs", headers=b.h, json={
        "title_ar": "stale", "sector_id": world.sector["plastics"], "quantity": 10, "unit": "طن", "specs_ar": "s",
        "delivery_governorate": "x", "expected_delivery_date": later}).json()["data"]
    q = {"unit_price": 100, "available_qty": 10, "lead_time_days": 5, "payment_terms": "cash"}
    qid = client.post(f"{API}/rfqs/{r['id']}/quotes", headers=f1.h, json=q).json()["data"]["id"]
    tid = client.post(f"{API}/quotes/{qid}/negotiate", headers=b.h).json()["data"]["thread_id"]
    client.post(f"{API}/rfqs/{r['id']}/quotes", headers=f1.h, json={**q, "unit_price": 150})
    assert client.get(f"{API}/threads/{tid}", headers=b.h).json()["data"]["agreed_amount"] == 1500
    client.post(f"{API}/quotes/{qid}/reject", headers=b.h)
    assert client.post(f"{API}/threads/{tid}/purchase-order", headers=b.h).status_code == 409
