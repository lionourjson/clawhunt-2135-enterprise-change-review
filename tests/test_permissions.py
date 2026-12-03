"""权限点 enterprise_change.review（S01 / D2 / 边界⑥）：401 / 403 / 角色链路。"""
from sqlalchemy import select

from app.models import Permission
from tests.conftest import HEADERS, STAFF_HEADERS


def test_missing_user_header_401(ctx):
    resp = ctx.client.get(
        "/api/admin/enterprise-change-requests",
        headers={"X-Org-Id": "org-a", "X-Site-Id": "site-1"},
    )
    assert resp.status_code == 401
    detail = resp.json()["detail"]
    assert detail["code"] == "UNAUTHENTICATED"


def test_staff_without_permission_403(ctx):
    resp = ctx.client.get("/api/admin/enterprise-change-requests", headers=STAFF_HEADERS)
    assert resp.status_code == 403
    detail = resp.json()["detail"]
    assert detail["code"] == "PERMISSION_DENIED"
    assert detail["data"]["permission"] == "enterprise_change.review"


def test_admin_with_permission_200(ctx):
    resp = ctx.client.get("/api/admin/enterprise-change-requests", headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


def test_permission_seeded(ctx):
    """D2：权限点已注册在 permissions 表。"""
    row = ctx.session.scalar(select(Permission).where(Permission.code == "enterprise_change.review"))
    assert row is not None
    assert row.enabled is True


def test_disabled_permission_403(ctx):
    row = ctx.session.scalar(select(Permission).where(Permission.code == "enterprise_change.review"))
    row.enabled = False
    ctx.session.flush()
    resp = ctx.client.get("/api/admin/enterprise-change-requests", headers=HEADERS)
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "PERMISSION_DENIED"


def test_approve_reject_also_require_permission(ctx):
    from tests.helpers import make_enterprise, make_request

    ent = make_enterprise(ctx.session)
    ecr = make_request(ctx.session, ent, diff={"address": {"old_value": "旧", "new_value": "新"}})
    resp = ctx.client.post(
        f"/api/admin/enterprise-change-requests/{ecr.id}/approve",
        json={"accepted_fields": ["address"]},
        headers=STAFF_HEADERS,
    )
    assert resp.status_code == 403
    resp = ctx.client.post(
        f"/api/admin/enterprise-change-requests/{ecr.id}/reject",
        json={"reason": "无权限员工的驳回"},
        headers=STAFF_HEADERS,
    )
    assert resp.status_code == 403
