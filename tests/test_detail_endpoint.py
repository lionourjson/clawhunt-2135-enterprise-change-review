"""S03：详情接口——diff、提交人、企业当前值；404 与 stale 标记。"""
from tests.conftest import HEADERS
from tests.helpers import make_enterprise, make_request

BASE = "/api/admin/enterprise-change-requests"


def test_detail_returns_diff_submitter_current_values(ctx):
    ent = make_enterprise(
        ctx.session,
        name="环宇智联科技（虚构）有限公司",
        street_code="ST0101",
        address="杭州市西湖区虚构路 1 号",
    )
    ecr = make_request(
        ctx.session,
        ent,
        submitted_by="u-staff",
        diff={
            "name": {"old_value": "环宇智联科技（虚构）有限公司", "new_value": "环宇智联科技（虚构）股份公司"},
            "street_code": {"old_value": "ST0101", "new_value": "ST0104"},
        },
    )
    resp = ctx.client.get(f"{BASE}/{ecr.id}", headers=HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == str(ecr.id)
    assert body["submitted_by"] == "u-staff"
    assert body["enterprise_id"] == str(ent.id)
    assert body["enterprise_name"] == "环宇智联科技（虚构）有限公司"
    assert body["status"] == "pending"
    diff = body["diff"]
    assert diff["name"]["old_value"] == "环宇智联科技（虚构）有限公司"
    assert diff["name"]["new_value"] == "环宇智联科技（虚构）股份公司"
    # 企业当前值来自 CRM 桩（未变更时等于 old_value，stale=False）
    assert diff["name"]["current_value"] == "环宇智联科技（虚构）有限公司"
    assert diff["name"]["stale"] is False
    assert diff["street_code"]["current_value"] == "ST0101"
    assert diff["street_code"]["stale"] is False


def test_detail_404_unknown_id(ctx):
    import uuid

    resp = ctx.client.get(f"{BASE}/{uuid.uuid4()}", headers=HEADERS)
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "REQUEST_NOT_FOUND"


def test_detail_404_other_org(ctx):
    ent = make_enterprise(ctx.session)
    ecr = make_request(ctx.session, ent, diff={"address": {"old_value": "a", "new_value": "b"}})
    other = {"X-Org-Id": "org-b", "X-Site-Id": "site-1", "X-User-Id": "u-admin"}
    resp = ctx.client.get(f"{BASE}/{ecr.id}", headers=other)
    assert resp.status_code == 404


def test_detail_stale_flag_when_crm_changed(ctx):
    """其他渠道已改过 CRM 值 → 详情里 stale=True（员工可见，审核会被 409 拦下）。"""
    ent = make_enterprise(ctx.session, name="旧名称")
    ecr = make_request(ctx.session, ent, diff={"name": {"old_value": "旧名称", "new_value": "新名称"}})
    ent.name = "被其他渠道改过的名称"
    ctx.session.flush()
    resp = ctx.client.get(f"{BASE}/{ecr.id}", headers=HEADERS)
    body = resp.json()
    assert body["diff"]["name"]["stale"] is True
    assert body["diff"]["name"]["current_value"] == "被其他渠道改过的名称"


def test_detail_404_when_enterprise_soft_deleted(ctx):
    from datetime import datetime, timezone

    ent = make_enterprise(ctx.session)
    ecr = make_request(ctx.session, ent, diff={"name": {"old_value": "a", "new_value": "b"}})
    ent.deleted_at = datetime.now(timezone.utc)
    ctx.session.flush()
    resp = ctx.client.get(f"{BASE}/{ecr.id}", headers=HEADERS)
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "ENTERPRISE_NOT_FOUND"


def test_detail_404_soft_deleted_request(ctx):
    from datetime import datetime, timezone

    ent = make_enterprise(ctx.session)
    ecr = make_request(ctx.session, ent, diff={"name": {"old_value": "a", "new_value": "b"}})
    ecr.deleted_at = datetime.now(timezone.utc)
    ctx.session.flush()
    resp = ctx.client.get(f"{BASE}/{ecr.id}", headers=HEADERS)
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "REQUEST_NOT_FOUND"
