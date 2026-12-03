"""S10：审核结果写审计日志 + outbox 事件 enterprise_change.reviewed。"""
from sqlalchemy import select

from app.models import AuditLog, OutboxEvent
from tests.conftest import HEADERS
from tests.helpers import make_enterprise, make_request

BASE = "/api/admin/enterprise-change-requests"


def _audit_rows(ctx, ecr_id):
    ctx.session.flush()
    return list(
        ctx.session.scalars(
            select(AuditLog).where(
                AuditLog.object_type == "enterprise_change_request", AuditLog.object_id == ecr_id
            )
        )
    )


def _outbox_rows(ctx, request_id):
    ctx.session.flush()
    rows = list(ctx.session.scalars(select(OutboxEvent).where(OutboxEvent.event_type == "enterprise_change.reviewed")))
    return [r for r in rows if r.payload.get("request_id") == str(request_id)]


def test_approve_writes_audit_and_outbox(ctx):
    ent = make_enterprise(ctx.session, name="旧企业名")
    ecr = make_request(ctx.session, ent, diff={"name": {"old_value": "旧企业名", "new_value": "新企业名"}})
    resp = ctx.client.post(f"{BASE}/{ecr.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert resp.status_code == 200

    audits = _audit_rows(ctx, ecr.id)
    assert len(audits) == 1
    a = audits[0]
    assert a.action == "enterprise_change.approve"
    assert a.actor_id == "u-admin"
    assert a.org_id == "org-a"
    assert a.site_id == "site-1"
    assert a.detail["result"] == "approved"
    assert a.detail["accepted_fields"] == ["name"]

    events = _outbox_rows(ctx, ecr.id)
    assert len(events) == 1
    ev = events[0]
    assert ev.status == "pending"
    assert ev.dispatched_at is None
    assert ev.payload["enterprise_id"] == str(ent.id)
    assert ev.payload["result"] == "approved"
    assert ev.payload["reviewed_by"] == "u-admin"


def test_reject_writes_audit_and_outbox(ctx):
    ent = make_enterprise(ctx.session)
    ecr = make_request(ctx.session, ent, diff={"name": {"old_value": "a", "new_value": "b"}})
    resp = ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "材料不足驳回"}, headers=HEADERS)
    assert resp.status_code == 200

    audits = _audit_rows(ctx, ecr.id)
    assert len(audits) == 1
    assert audits[0].action == "enterprise_change.reject"
    assert audits[0].detail["result"] == "rejected"
    assert audits[0].detail["reason"] == "材料不足驳回"

    events = _outbox_rows(ctx, ecr.id)
    assert len(events) == 1
    assert events[0].payload["result"] == "rejected"


def test_partial_outbox_result(ctx):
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
        json={"accepted_fields": ["name"], "reason": "部分通过"},
        headers=HEADERS,
    )
    assert resp.status_code == 200
    audits = _audit_rows(ctx, ecr.id)
    assert audits[0].detail["result"] == "partially_approved"
    assert audits[0].detail["not_accepted_fields"] == ["street_code"]
    events = _outbox_rows(ctx, ecr.id)
    assert events[0].payload["result"] == "partially_approved"


def test_failed_attempt_writes_no_success_audit(ctx):
    """失败尝试（重复审核 409）不写「审核成功」的审计行。"""
    ent = make_enterprise(ctx.session)
    ecr = make_request(ctx.session, ent, diff={"name": {"old_value": "a", "new_value": "b"}})
    ctx.client.post(f"{BASE}/{ecr.id}/reject", json={"reason": "第一次驳回"}, headers=HEADERS)
    before = len(_audit_rows(ctx, ecr.id))
    assert before == 1
    ctx.client.post(f"{BASE}/{ecr.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    after = _audit_rows(ctx, ecr.id)
    assert len(after) == 1  # 409 尝试没有新增审计行
