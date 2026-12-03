"""S07：reject——reason 5–200 字边界；驳回不动 CRM。"""
from tests.conftest import HEADERS
from tests.helpers import RecordingCrmStub, make_enterprise, make_request, override_crm

BASE = "/api/admin/enterprise-change-requests"


def _mk(ctx):
    ent = make_enterprise(ctx.session, name="旧企业名")
    return ent, make_request(ctx.session, ent, diff={"name": {"old_value": "旧企业名", "new_value": "新企业名"}})


def test_reject_5_chars_ok(ctx):
    ent, ecr = _mk(ctx)
    resp = ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "12345"}, headers=HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "rejected"
    assert body["reason"] == "12345"
    assert body["reviewed_by"] == "u-admin"


def test_reject_200_chars_ok(ctx):
    ent, ecr = _mk(ctx)
    resp = ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "驳" * 200}, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["reason"] == "驳" * 200


def test_reject_4_chars_422(ctx):
    ent, ecr = _mk(ctx)
    resp = ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "1234"}, headers=HEADERS)
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail["code"] == "REASON_LENGTH"
    assert detail["data"]["length"] == 4


def test_reject_201_chars_422(ctx):
    ent, ecr = _mk(ctx)
    resp = ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "驳" * 201}, headers=HEADERS)
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "REASON_LENGTH"


def test_reject_blank_reason_422(ctx):
    ent, ecr = _mk(ctx)
    resp = ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "   "}, headers=HEADERS)
    assert resp.status_code == 422


def test_reject_does_not_touch_crm(ctx):
    stub = RecordingCrmStub()
    override_crm(ctx.client, stub)
    ent, ecr = _mk(ctx)
    resp = ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "材料不足驳回"}, headers=HEADERS)
    assert resp.status_code == 200
    assert stub.update_calls == []  # 驳回不回写 CRM
    assert ent.name == "旧企业名"
