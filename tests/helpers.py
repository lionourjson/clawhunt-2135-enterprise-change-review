"""测试数据工厂 + 录制型 CRM 桩（AC2 用）。全部数据虚构。"""
import uuid

from sqlalchemy.orm import Session

from app.models import (
    CrmEnterprise,
    EnterpriseChangeRequest,
    GEO_OK,
    STATUS_PENDING,
)
from app.models.base import utcnow
from app.services.crm import StubCrmClient
from app.services.crm import get_crm_client

ORG = "org-a"
SITE = "site-1"


def make_enterprise(
    db: Session,
    *,
    name: str = "虚构测试企业一号",
    street_code: str = "ST0101",
    address: str = "杭州市西湖区虚构路 1 号",
    contact_phone: str = "0571-0000000",
    business_scope: str = "软件开发",
    org_id: str = ORG,
    site_id: str = SITE,
) -> CrmEnterprise:
    ent = CrmEnterprise(
        id=uuid.uuid4(),
        org_id=org_id,
        site_id=site_id,
        created_by="tester",
        name=name,
        street_code=street_code,
        address=address,
        contact_phone=contact_phone,
        business_scope=business_scope,
        street_geo_status=GEO_OK,
    )
    db.add(ent)
    db.flush()
    return ent


def make_request(
    db: Session,
    ent: CrmEnterprise,
    *,
    diff: dict,
    status: str = STATUS_PENDING,
    submitted_by: str = "u-staff",
    submitted_at=None,
    reason: str | None = None,
    reviewed_by: str | None = None,
    org_id: str = ORG,
    site_id: str = SITE,
) -> EnterpriseChangeRequest:
    ecr = EnterpriseChangeRequest(
        id=uuid.uuid4(),
        org_id=org_id,
        site_id=site_id,
        created_by=submitted_by,
        enterprise_id=ent.id,
        submitted_by=submitted_by,
        submitted_at=submitted_at or utcnow(),
        status=status,
        diff=diff,
        reason=reason,
        reviewed_by=reviewed_by,
        reviewed_at=utcnow() if reviewed_by else None,
    )
    db.add(ecr)
    db.flush()
    return ecr


class RecordingCrmStub(StubCrmClient):
    """录制型桩：记录 update_enterprise_profile / get_enterprise_profile 收到的参数（AC2 断言用）。"""

    def __init__(self) -> None:
        self.update_calls: list[dict] = []
        self.get_calls: int = 0

    def get_enterprise_profile(self, db, org_id, site_id, enterprise_id):
        self.get_calls += 1
        return super().get_enterprise_profile(db, org_id, site_id, enterprise_id)

    def update_enterprise_profile(self, db, org_id, site_id, enterprise_id, fields, updated_by):
        self.update_calls.append(
            {"fields": dict(fields), "updated_by": updated_by, "enterprise_id": str(enterprise_id)}
        )
        return super().update_enterprise_profile(db, org_id, site_id, enterprise_id, fields, updated_by)


def override_crm(client, stub: RecordingCrmStub) -> None:
    client.app.dependency_overrides[get_crm_client] = lambda: stub
