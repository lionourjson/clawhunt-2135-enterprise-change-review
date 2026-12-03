"""S02：列表接口——筛选（status / 企业名称 / 提交时间）+ 每页 20 条。"""
from datetime import timedelta

from app.models.base import utcnow
from tests.conftest import HEADERS
from tests.helpers import make_enterprise, make_request

LIST_URL = "/api/admin/enterprise-change-requests"


def test_empty_list(ctx):
    resp = ctx.client.get(LIST_URL, headers=HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 0
    assert body["items"] == []
    assert body["page"] == 1
    assert body["page_size"] == 20


def test_seeded_requests_listed_desc(ctx):
    ent = make_enterprise(ctx.session)
    now = utcnow()
    r1 = make_request(ctx.session, ent, diff={"address": {"old_value": "a", "new_value": "b"}}, submitted_at=now - timedelta(hours=3))
    r2 = make_request(ctx.session, ent, diff={"name": {"old_value": "x", "new_value": "y"}}, submitted_at=now - timedelta(hours=1))
    resp = ctx.client.get(LIST_URL, headers=HEADERS)
    body = resp.json()
    assert body["total"] == 2
    ids = [item["id"] for item in body["items"]]
    assert ids == [str(r2.id), str(r1.id)]
    first = body["items"][0]
    assert first["enterprise_name"] == ent.name
    assert first["submitted_by"] == "u-staff"
    assert first["status"] == "pending"
    assert set(first["fields"]) == {"name"}


def test_filter_status(ctx):
    from app.models import STATUS_APPROVED

    ent = make_enterprise(ctx.session)
    make_request(ctx.session, ent, diff={"address": {"old_value": "a", "new_value": "b"}})
    make_request(ctx.session, ent, diff={"name": {"old_value": "x", "new_value": "y"}}, status=STATUS_APPROVED)
    resp = ctx.client.get(LIST_URL, params={"status": "pending"}, headers=HEADERS)
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["status"] == "pending"
    resp = ctx.client.get(LIST_URL, params={"status": "approved"}, headers=HEADERS)
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["status"] == "approved"


def test_filter_status_invalid_422(ctx):
    resp = ctx.client.get(LIST_URL, params={"status": "bogus"}, headers=HEADERS)
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "INVALID_STATUS"


def test_filter_enterprise_name(ctx):
    ent_a = make_enterprise(ctx.session, name="环宇智联科技（虚构）有限公司")
    ent_b = make_enterprise(ctx.session, name="山海供应链（虚构）有限公司")
    make_request(ctx.session, ent_a, diff={"address": {"old_value": "a", "new_value": "b"}})
    make_request(ctx.session, ent_b, diff={"name": {"old_value": "x", "new_value": "y"}})
    resp = ctx.client.get(LIST_URL, params={"enterprise_name": "山海"}, headers=HEADERS)
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["enterprise_name"] == ent_b.name


def test_filter_submitted_time_range(ctx):
    ent = make_enterprise(ctx.session)
    now = utcnow()
    r_old = make_request(ctx.session, ent, diff={"address": {"old_value": "a", "new_value": "b"}}, submitted_at=now - timedelta(days=10))
    r_new = make_request(ctx.session, ent, diff={"name": {"old_value": "x", "new_value": "y"}}, submitted_at=now - timedelta(days=1))
    resp = ctx.client.get(
        LIST_URL,
        params={"submitted_from": (now - timedelta(days=5)).isoformat()},
        headers=HEADERS,
    )
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == str(r_new.id)
    resp = ctx.client.get(
        LIST_URL,
        params={"submitted_to": (now - timedelta(days=5)).isoformat()},
        headers=HEADERS,
    )
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["id"] == str(r_old.id)


def test_filter_time_invalid_422(ctx):
    resp = ctx.client.get(LIST_URL, params={"submitted_from": "not-a-time"}, headers=HEADERS)
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "INVALID_TIME"


def test_default_page_size_20_and_pagination(ctx):
    ent = make_enterprise(ctx.session)
    now = utcnow()
    for i in range(25):
        make_request(
            ctx.session,
            ent,
            diff={"address": {"old_value": str(i), "new_value": f"b{i}"}},
            submitted_at=now - timedelta(minutes=i),
        )
    resp = ctx.client.get(LIST_URL, headers=HEADERS)
    body = resp.json()
    assert body["total"] == 25
    assert body["page_size"] == 20
    assert len(body["items"]) == 20
    resp2 = ctx.client.get(LIST_URL, params={"page": 2}, headers=HEADERS)
    body2 = resp2.json()
    assert len(body2["items"]) == 5
    page1_ids = {item["id"] for item in body["items"]}
    page2_ids = {item["id"] for item in body2["items"]}
    assert not (page1_ids & page2_ids)


def test_page_size_over_limit_422(ctx):
    resp = ctx.client.get(LIST_URL, params={"page_size": 21}, headers=HEADERS)
    assert resp.status_code == 422


def test_page_size_under_limit_ok(ctx):
    resp = ctx.client.get(LIST_URL, params={"page_size": 5}, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["page_size"] == 5


def test_org_isolation(ctx):
    ent = make_enterprise(ctx.session, org_id="org-a")
    make_request(ctx.session, ent, diff={"address": {"old_value": "a", "new_value": "b"}})
    other = {"X-Org-Id": "org-b", "X-Site-Id": "site-1", "X-User-Id": "u-admin"}
    resp = ctx.client.get(LIST_URL, headers=other)
    assert resp.status_code == 200
    assert resp.json()["total"] == 0
