"""S08–S09 / AC1：重复审核 409、CRM 值已变化 409（STALE_CHANGE）。"""
from tests.conftest import HEADERS
from tests.helpers import RecordingCrmStub, make_enterprise, make_request, override_crm

BASE = "/api/admin/enterprise-change-requests"


def _mk_pending(ctx, name="旧企业名"):
    ent = make_enterprise(ctx.session, name=name)
    ecr = make_request(ctx.session, ent, diff={"name": {"old_value": name, "new_value": "新企业名"}})
    return ent, ecr


def test_duplicate_review_409_after_approve(ctx):
    ent, ecr = _mk_pending(ctx)
    r1 = ctx.client.post(f"{BASE}/{ecr.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert r1.status_code == 200
    r2 = ctx.client.post(f"{BASE}/{ecr.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert r2.status_code == 409
    detail = r2.json()["detail"]
    assert detail["code"] == "ALREADY_REVIEWED"
    assert detail["data"]["status"] == "approved"
    r3 = ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "重复驳回也应被拒"}, headers=HEADERS)
    assert r3.status_code == 409
    assert r3.json()["detail"]["code"] == "ALREADY_REVIEWED"


def test_duplicate_review_409_after_reject(ctx):
    ent, ecr = _mk_pending(ctx)
    r1 = ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "材料不足驳回"}, headers=HEADERS)
    assert r1.status_code == 200
    r2 = ctx.client.post(f"{BASE}/{ecr.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert r2.status_code == 409
    assert r2.json()["detail"]["code"] == "ALREADY_REVIEWED"


def test_stale_change_409(ctx):
    """AC1：CRM 值已变化 409——回写前校验 CRM 当前值仍等于 diff.old_value。"""
    ent, ecr = _mk_pending(ctx, name="旧企业名")
    # 另一渠道把 CRM 当前值改掉（old_value 对不上了）
    ent.name = "被其他渠道改过的名称"
    ctx.session.flush()
    resp = ctx.client.post(f"{BASE}/{ecr.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert resp.status_code == 409
    detail = resp.json()["detail"]
    assert detail["code"] == "STALE_CHANGE"
    assert "刷新" in detail["message"]
    assert detail["data"]["stale_fields"] == ["name"]


def test_stale_no_partial_write_on_stale(ctx):
    """409 时 CRM 桩零写入（fail-closed，不准半写）。"""
    stub = RecordingCrmStub()
    override_crm(ctx.client, stub)
    ent, ecr = _mk_pending(ctx, name="旧企业名")
    ent.name = "被其他渠道改过的名称"
    ctx.session.flush()
    resp = ctx.client.post(f"{BASE}/{ecr.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert resp.status_code == 409
    assert stub.update_calls == []


def test_stale_checks_all_accepted_fields_and_lists_each(ctx):
    ent = make_enterprise(ctx.session, name="旧企业名", street_code="ST0101")
    ecr = make_request(
        ctx.session,
        ent,
        diff={
            "name": {"old_value": "旧企业名", "new_value": "新企业名"},
            "street_code": {"old_value": "ST0101", "new_value": "ST0104"},
        },
    )
    ent.street_code = "ST0199"  # 只有 street_code 过期
    ctx.session.flush()
    resp = ctx.client.post(
        f"{BASE}/{ecr.id}/approve",
        json={"accepted_fields": ["name", "street_code"]},
        headers=HEADERS,
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["data"]["stale_fields"] == ["street_code"]
    ctx.session.flush()
    assert ent.name == "旧企业名"  # name 未被顺带写坏


def test_approve_ok_when_value_unchanged(ctx):
    ent, ecr = _mk_pending(ctx, name="旧企业名")
    resp = ctx.client.post(f"{BASE}/{ecr.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert resp.status_code == 200
