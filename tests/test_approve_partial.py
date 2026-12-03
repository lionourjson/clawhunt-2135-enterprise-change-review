"""S05–S06 / AC2：部分通过——CRM 桩只收到 accepted_fields 中的字段。"""
from sqlalchemy import select

from app.models import CrmEnterprise, EnterpriseChangeRequest
from tests.conftest import HEADERS
from tests.helpers import RecordingCrmStub, make_enterprise, make_request, override_crm

BASE = "/api/admin/enterprise-change-requests"


def test_partial_status_and_reason_recorded(ctx):
    ent = make_enterprise(ctx.session, name="旧企业名", street_code="ST0101")
    ecr = make_request(
        ctx.session,
        ent,
        diff={
            "name": {"old_value": "旧企业名", "new_value": "新企业名"},
            "street_code": {"old_value": "ST0101", "new_value": "ST0104"},
        },
    )
    resp = ctx.client.post(
        f"{BASE}/{ecr.id}/approve",
        json={"accepted_fields": ["name"], "reason": "街道变更材料待补，先通过名称"},
        headers=HEADERS,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "partially_approved"
    assert body["accepted_fields"] == ["name"]
    assert body["not_accepted_fields"] == ["street_code"]
    ctx.session.flush()
    row = ctx.session.scalar(
        select(EnterpriseChangeRequest).where(EnterpriseChangeRequest.id == ecr.id)
    )
    assert row.reason == "街道变更材料待补，先通过名称"
    assert row.status == "partially_approved"


def test_partial_requires_reason_422(ctx):
    ent = make_enterprise(ctx.session, name="旧企业名", street_code="ST0101")
    ecr = make_request(
        ctx.session,
        ent,
        diff={
            "name": {"old_value": "旧企业名", "new_value": "新企业名"},
            "street_code": {"old_value": "ST0101", "new_value": "ST0104"},
        },
    )
    resp = ctx.client.post(f"{BASE}/{ecr.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail["code"] == "REASON_REQUIRED"
    assert detail["data"]["not_accepted_fields"] == ["street_code"]


def test_partial_blank_reason_422(ctx):
    ent = make_enterprise(ctx.session, name="旧企业名", street_code="ST0101")
    ecr = make_request(
        ctx.session,
        ent,
        diff={
            "name": {"old_value": "旧企业名", "new_value": "新企业名"},
            "street_code": {"old_value": "ST0101", "new_value": "ST0104"},
        },
    )
    resp = ctx.client.post(
        f"{BASE}/{ecr.id}/approve",
        json={"accepted_fields": ["name"], "reason": "   "},
        headers=HEADERS,
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "REASON_REQUIRED"


def test_crm_stub_receives_only_accepted_fields(ctx):
    """AC2：部分通过时 CRM 桩只收到 accepted_fields 中的字段（测试断言）。"""
    stub = RecordingCrmStub()
    override_crm(ctx.client, stub)
    ent = make_enterprise(ctx.session, name="旧企业名", street_code="ST0101", address="旧地址")
    ecr = make_request(
        ctx.session,
        ent,
        diff={
            "name": {"old_value": "旧企业名", "new_value": "新企业名"},
            "street_code": {"old_value": "ST0101", "new_value": "ST0104"},
            "address": {"old_value": "旧地址", "new_value": "新地址"},
        },
    )
    resp = ctx.client.post(
        f"{BASE}/{ecr.id}/approve",
        json={"accepted_fields": ["name"], "reason": "只通过名称"},
        headers=HEADERS,
    )
    assert resp.status_code == 200
    # 桩收到的 update 调用恰好 1 次，且字段恰好只有 name
    assert len(stub.update_calls) == 1
    call = stub.update_calls[0]
    assert set(call["fields"].keys()) == {"name"}
    assert call["fields"]["name"] == "新企业名"
    assert call["updated_by"] == "u-admin"
    # 全量通过时桩收到全部字段（对照）
    resp2 = ctx.client.post(
        f"{BASE}/{ecr.id}/approve",
        json={"accepted_fields": ["name", "street_code", "address"]},
        headers=HEADERS,
    )
    assert resp2.status_code == 409  # 已审过，不产生新调用
    assert len(stub.update_calls) == 1


def test_partial_writes_crm_only_accepted_field(ctx):
    ent = make_enterprise(ctx.session, name="旧企业名", street_code="ST0101")
    ecr = make_request(
        ctx.session,
        ent,
        diff={
            "name": {"old_value": "旧企业名", "new_value": "新企业名"},
            "street_code": {"old_value": "ST0101", "new_value": "ST0104"},
        },
    )
    resp = ctx.client.post(
        f"{BASE}/{ecr.id}/approve",
        json={"accepted_fields": ["name"], "reason": "只通过名称"},
        headers=HEADERS,
    )
    assert resp.status_code == 200
    ctx.session.flush()
    row = ctx.session.get(CrmEnterprise, ent.id)
    assert row.name == "新企业名"
    assert row.street_code == "ST0101"  # 未接受字段不动 CRM
