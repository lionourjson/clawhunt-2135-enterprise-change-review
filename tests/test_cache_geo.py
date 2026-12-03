"""通过审核后的首页/地图缓存和街道落点失效处理。"""
from app.models import CrmEnterprise, GEO_OK, GEO_PENDING_RECOMPUTE
from app.services.cache import enterprise_cache_keys
from tests.conftest import HEADERS
from tests.helpers import make_enterprise, make_request

BASE = "/api/admin/enterprise-change-requests"


def _put_cache(ctx, enterprise):
    keys = enterprise_cache_keys(enterprise.org_id, enterprise.site_id, enterprise.id)
    for key in keys:
        ctx.cache.set(key, "cached")
    return keys


def test_street_code_change_marks_geo_pending(ctx):
    """AC3：street_code 变更通过后，该企业落点被标记为待重新计算。"""
    enterprise = make_enterprise(ctx.session, street_code="ST0101")
    request = make_request(ctx.session, enterprise, diff={"street_code": {"old_value": "ST0101", "new_value": "ST0102"}})
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["street_code"]}, headers=HEADERS)
    assert response.status_code == 200
    ctx.session.flush()
    assert enterprise.street_geo_status == GEO_PENDING_RECOMPUTE
    assert enterprise.street_geo_marked_at is not None


def test_street_code_not_accepted_geo_unchanged(ctx):
    enterprise = make_enterprise(ctx.session, name="旧名", street_code="ST0101")
    request = make_request(ctx.session, enterprise, diff={
        "name": {"old_value": "旧名", "new_value": "新名"},
        "street_code": {"old_value": "ST0101", "new_value": "ST0102"},
    })
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name"], "reason": "仅通过名称"}, headers=HEADERS)
    assert response.status_code == 200
    assert enterprise.street_geo_status == GEO_OK
    assert enterprise.street_geo_marked_at is None


def test_reject_does_not_mark_geo(ctx):
    enterprise = make_enterprise(ctx.session, street_code="ST0101")
    request = make_request(ctx.session, enterprise, diff={"street_code": {"old_value": "ST0101", "new_value": "ST0102"}})
    response = ctx.client.post(f"{BASE}/{request.id}/reject", json={"reason": "资料不完整"}, headers=HEADERS)
    assert response.status_code == 200
    assert enterprise.street_geo_status == GEO_OK
    assert enterprise.street_geo_marked_at is None


def test_no_street_code_change_does_not_mark_geo(ctx):
    enterprise = make_enterprise(ctx.session, name="旧名")
    request = make_request(ctx.session, enterprise, diff={"name": {"old_value": "旧名", "new_value": "新名"}})
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert response.status_code == 200
    assert enterprise.street_geo_status == GEO_OK
    assert enterprise.street_geo_marked_at is None


def test_cache_keys_cleared_after_approval(ctx):
    enterprise = make_enterprise(ctx.session, name="旧名")
    keys = _put_cache(ctx, enterprise)
    request = make_request(ctx.session, enterprise, diff={"name": {"old_value": "旧名", "new_value": "新名"}})
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert response.status_code == 200
    assert all(ctx.cache.get(key) is None for key in keys)


def test_cache_keys_cleared_after_partial_approval(ctx):
    enterprise = make_enterprise(ctx.session, name="旧名", street_code="ST0101")
    keys = _put_cache(ctx, enterprise)
    request = make_request(ctx.session, enterprise, diff={
        "name": {"old_value": "旧名", "new_value": "新名"},
        "street_code": {"old_value": "ST0101", "new_value": "ST0102"},
    })
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name"], "reason": "仅通过名称"}, headers=HEADERS)
    assert response.status_code == 200
    assert all(ctx.cache.get(key) is None for key in keys)


def test_reject_keeps_cache_keys(ctx):
    enterprise = make_enterprise(ctx.session)
    keys = _put_cache(ctx, enterprise)
    request = make_request(ctx.session, enterprise, diff={"name": {"old_value": enterprise.name, "new_value": "新名"}})
    response = ctx.client.post(f"{BASE}/{request.id}/reject", json={"reason": "资料不完整"}, headers=HEADERS)
    assert response.status_code == 200
    assert all(ctx.cache.get(key) == "cached" for key in keys)
