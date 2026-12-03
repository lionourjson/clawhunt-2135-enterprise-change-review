"""模型包：全部模型在此导入注册（Base.metadata 与 alembic autoreuse 依赖这里）。"""
from app.models.audit_log import AuditLog
from app.models.base import AuditMixin, Base, new_uuid, soft_delete_filter, utcnow
from app.models.crm_enterprise import (
    GEO_OK,
    GEO_PENDING_RECOMPUTE,
    CrmEnterprise,
)
from app.models.enterprise_change_request import (
    ALL_STATUSES,
    STATUS_APPROVED,
    STATUS_PARTIALLY_APPROVED,
    STATUS_PENDING,
    STATUS_REJECTED,
    EnterpriseChangeRequest,
)
from app.models.outbox_event import OutboxEvent
from app.models.permission import (
    PERM_ENTERPRISE_CHANGE_REVIEW,
    Permission,
    RolePermission,
    UserRole,
)

__all__ = [
    "AuditLog",
    "AuditMixin",
    "Base",
    "new_uuid",
    "soft_delete_filter",
    "utcnow",
    "GEO_OK",
    "GEO_PENDING_RECOMPUTE",
    "CrmEnterprise",
    "ALL_STATUSES",
    "STATUS_APPROVED",
    "STATUS_PARTIALLY_APPROVED",
    "STATUS_PENDING",
    "STATUS_REJECTED",
    "EnterpriseChangeRequest",
    "OutboxEvent",
    "PERM_ENTERPRISE_CHANGE_REVIEW",
    "Permission",
    "RolePermission",
    "UserRole",
]
