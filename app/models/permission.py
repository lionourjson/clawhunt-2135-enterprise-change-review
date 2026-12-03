"""权限点注册（D2）+ 角色/用户桩（S2-IAM 对接桩）。

- permissions：权限点登记表（本单种子写入 enterprise_change.review）；
- role_permissions：角色 → 权限点映射；
- user_roles：用户 → 角色（S2-IAM 桩：真实接入时调用者身份与角色由 S2-IAM 的
  get_current_user / require_permission 依赖提供，见 README 对接点）。
"""
import uuid

from sqlalchemy import Boolean, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, Base

PERM_ENTERPRISE_CHANGE_REVIEW = "enterprise_change.review"


class Permission(AuditMixin, Base):
    __tablename__ = "permissions"
    __table_args__ = (
        UniqueConstraint("code", name="uq_permissions_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class RolePermission(AuditMixin, Base):
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_code", "permission_code", name="uq_role_permissions_role_perm"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    role_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    permission_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)


class UserRole(AuditMixin, Base):
    __tablename__ = "user_roles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    role_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
