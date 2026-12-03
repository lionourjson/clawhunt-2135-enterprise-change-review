"""统一基类：多租户字段 + 时间戳 + 软删除（沿用 J16 模板，soft_delete_filter 修复为必须传模型类）。

所有业务表继承 Base。约定：
- id 用 UUID（应用端 uuid4 生成）；
- org_id / site_id 做多租户隔离，查询必须带 org_id 过滤；
- created_by 记创建人（测试用虚构值，如 u-admin / u-staff）；
- deleted_at 非空即视为已删除（软删除），业务查询统一用 ``app.models.base.soft_delete_filter(Model)``。
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class OrgMixin:
    """多租户字段。"""

    org_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)


class TimestampMixin:
    """时间戳 + 软删除字段。金额字段不放这里；本单无金额字段（约定金额以分存整数，不适用）。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AuditMixin(OrgMixin, TimestampMixin):
    pass


def new_uuid() -> uuid.UUID:
    return uuid.uuid4()


def soft_delete_filter(model):
    """软删除过滤条件：deleted_at IS NULL。

    必须传模型类（mixin 上无法直接编译条件），例如 ``soft_delete_filter(EnterpriseChangeRequest)``。
    """
    return model.deleted_at.is_(None)


# 时间戳统一存 UTC
def utcnow() -> datetime:
    return datetime.now(timezone.utc)
