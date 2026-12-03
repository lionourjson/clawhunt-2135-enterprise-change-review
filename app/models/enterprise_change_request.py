"""企业资料变更申请（本单核心对象）。

diff 的形状（JSONB）：``{"字段名": {"old_value": "...", "new_value": "..."}}``，
可含多个字段；字段取值空间 = crm_enterprises.profile() 的键
（name / street_code / address / contact_phone / business_scope）。
"""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, Base

STATUS_PENDING = "pending"
STATUS_APPROVED = "approved"
STATUS_PARTIALLY_APPROVED = "partially_approved"
STATUS_REJECTED = "rejected"
ALL_STATUSES = (STATUS_PENDING, STATUS_APPROVED, STATUS_PARTIALLY_APPROVED, STATUS_REJECTED)


class EnterpriseChangeRequest(AuditMixin, Base):
    __tablename__ = "enterprise_change_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','approved','partially_approved','rejected')",
            name="ck_ecr_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    enterprise_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    submitted_by: Mapped[str] = mapped_column(String(64), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=STATUS_PENDING, index=True)
    diff: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
