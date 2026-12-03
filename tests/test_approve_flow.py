"""全量通过请求的字段边界校验与审核行为。"""
from sqlalchemy import select

from app.models import AuditLog, CrmEnterprise, EnterpriseChangeRequest, OutboxEvent
from tests.conftest import HEADERS
from tests.helpers import make_enterprise, make_request

BASE = "/api/admin/enterprise-change-requests"


def test_approve_all_fields_full_approval(ctx):
    enterprise = make_enterprise(ctx.session, name="旧名", street_code="ST0101")
    request = make_request(ctx.session, enterprise, diff={
        "name": {"old_value": "旧名", "new_value": "新名"},
        "street_code": {"old_value": "ST0101", "new_value": "ST0102"},
    })
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name", "street_code"]}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert set(response.json()["accepted_fields"]) == {"name", "street_code"}
    ctx.session.flush()
    assert ctx.session.get(CrmEnterprise, enterprise.id).name == "新名"
    assert ctx.session.get(CrmEnterprise, enterprise.id).street_code == "ST0102"
    assert ctx.session.scalar(select(EnterpriseChangeRequest).where(EnterpriseChangeRequest.id == request.id)).status == "approved"
    assert ctx.session.scalar(select(AuditLog).where(AuditLog.object_id == request.id)) is not None
    assert ctx.session.scalar(select(OutboxEvent).where(OutboxEvent.payload["request_id"].astext == str(request.id))) is not None


def test_approve_reason_optional_when_all_fields_accepted(ctx):
    enterprise = make_enterprise(ctx.session, name="旧名")
    request = make_request(ctx.session, enterprise, diff={"name": {"old_value": "旧名", "new_value": "新名"}})
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["status"] == "approved"


def test_approve_empty_fields_rejected(ctx):
    enterprise = make_enterprise(ctx.session)
    request = make_request(ctx.session, enterprise, diff={"name": {"old_value": enterprise.name, "new_value": "新名"}})
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": []}, headers=HEADERS)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "EMPTY_ACCEPTED_FIELDS"


def test_approve_unknown_field_rejected(ctx):
    enterprise = make_enterprise(ctx.session)
    request = make_request(ctx.session, enterprise, diff={"name": {"old_value": enterprise.name, "new_value": "新名"}})
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["unlisted"]}, headers=HEADERS)
    assert response.status_code == 422
    assert response.json()["detail"]["data"]["unknown_fields"] == ["unlisted"]


def test_approve_deduplicates_accepted_fields(ctx):
    enterprise = make_enterprise(ctx.session, name="旧名")
    request = make_request(ctx.session, enterprise, diff={"name": {"old_value": "旧名", "new_value": "新名"}})
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name", "name"]}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["accepted_fields"] == ["name"]


def test_approve_reason_over_200_rejected(ctx):
    enterprise = make_enterprise(ctx.session, name="旧名", street_code="ST0101")
    request = make_request(ctx.session, enterprise, diff={
        "name": {"old_value": "旧名", "new_value": "新名"},
        "street_code": {"old_value": "ST0101", "new_value": "ST0102"},
    })
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name"], "reason": "x" * 201}, headers=HEADERS)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "REASON_LENGTH"


def test_approve_unknown_request_returns_404(ctx):
    import uuid
    response = ctx.client.post(f"{BASE}/{uuid.uuid4()}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "REQUEST_NOT_FOUND"


def test_approve_soft_deleted_request_returns_404(ctx):
    from app.models.base import utcnow
    enterprise = make_enterprise(ctx.session)
    request = make_request(ctx.session, enterprise, diff={"name": {"old_value": enterprise.name, "new_value": "新名"}})
    request.deleted_at = utcnow()
    ctx.session.flush()
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name"]}, headers=HEADERS)
    assert response.status_code == 404


def test_approve_rejects_long_reason_for_full_approval(ctx):
    enterprise = make_enterprise(ctx.session, name="旧名")
    request = make_request(ctx.session, enterprise, diff={"name": {"old_value": "旧名", "new_value": "新名"}})
    response = ctx.client.post(f"{BASE}/{request.id}/approve", json={"accepted_fields": ["name"], "reason": "x" * 201}, headers=HEADERS)
    assert response.status_code == 422
