"""CRM 企业记录（S2-CRM 核心对象的桩表）。

真实接入时这张表由 S2-CRM 工单提供，本单只通过 app/services/crm.py 的
``CrmClient`` 接口读写，不直接 join 业务查询以外的地方。
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, Base

# 街道落点状态
GEO_OK = "ok"
GEO_PENDING_RECOMPUTE = "pending_recompute"


class CrmEnterprise(AuditMixin, Base):
    __tablename__ = "crm_enterprises"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    # 以下四个字段是员工资料变更可能涉及的字段（diff 的取值空间）
    street_code: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    address: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    contact_phone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    business_scope: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 街道落点（S3-MINI 地理编码工单维护）：street_code 被审核通过修改后置为 pending_recompute
    street_geo_status: Mapped[str] = mapped_column(String(24), nullable=False, default=GEO_OK)
    street_geo_marked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def profile(self) -> dict[str, str]:
        """当前企业资料（CRM get_enterprise_profile 桩返回的内容）。"""
        return {
            "name": self.name,
            "street_code": self.street_code,
            "address": self.address,
            "contact_phone": self.contact_phone,
            "business_scope": self.business_scope,
        }
