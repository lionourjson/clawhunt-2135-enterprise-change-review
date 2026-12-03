"""S2-CRM 对接桩：CRM 企业记录的读写接口。

真实接入点（README 同步说明）：
- 用 S2-CRM 提供的客户端替换 ``get_crm_client`` 的返回值（FastAPI 依赖注入），
  接口签名保持 ``CrmClient`` 协议即可，业务代码不改。
- 桩的持久层是本包的 ``crm_enterprises`` 表（CRM 核心对象的替身）。
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.crm_enterprise import CrmEnterprise
from app.models.base import soft_delete_filter, utcnow


class CrmClient:
    """CRM 客户端接口（桩基类，子类按协议覆写）。"""

    def get_enterprise_profile(
        self, db: Session, org_id: str, site_id: str, enterprise_id
    ) -> dict[str, str] | None:
        raise NotImplementedError

    def update_enterprise_profile(
        self,
        db: Session,
        org_id: str,
        site_id: str,
        enterprise_id,
        fields: dict[str, str],
        updated_by: str,
    ) -> bool:
        raise NotImplementedError


class StubCrmClient(CrmClient):
    """接口桩：直接读写 crm_enterprises 表（S2-CRM 未交付时用）。"""

    def get_enterprise_profile(
        self, db: Session, org_id: str, site_id: str, enterprise_id
    ) -> dict[str, str] | None:
        row = _find_enterprise(db, org_id, site_id, enterprise_id)
        if row is None:
            return None
        return row.profile()

    def update_enterprise_profile(
        self,
        db: Session,
        org_id: str,
        site_id: str,
        enterprise_id,
        fields: dict[str, str],
        updated_by: str,
    ) -> bool:
        row = _find_enterprise(db, org_id, site_id, enterprise_id)
        if row is None:
            return False
        for field, value in fields.items():
            setattr(row, field, value)
        row.updated_at = utcnow()
        db.flush()
        return True


def _find_enterprise(db: Session, org_id: str, site_id: str, enterprise_id):
    return db.scalar(
        select(CrmEnterprise).where(
            CrmEnterprise.id == enterprise_id,
            CrmEnterprise.org_id == org_id,
            CrmEnterprise.site_id == site_id,
            soft_delete_filter(CrmEnterprise),
        )
    )


def get_crm_client() -> CrmClient:
    """FastAPI 依赖：真实接入时把这里换成 S2-CRM 的客户端构造。"""
    return StubCrmClient()
