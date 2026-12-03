"""初始迁移：#2135 企业资料变更审核相关的 7 张表。

Revision ID: 0001
Revises:
Create Date: 2026-11-21

表清单：
- crm_enterprises            S2-CRM 企业记录桩（含街道落点标记字段）
- enterprise_change_requests 变更申请（diff JSONB + 状态机 CHECK）
- audit_logs                 审计日志
- outbox_events              outbox 事件（enterprise_change.reviewed）
- permissions                权限点注册
- role_permissions           角色 → 权限点
- user_roles                 用户 → 角色（S2-IAM 桩）

全部业务表带统一基类字段：id(UUID)、org_id、site_id、created_at、created_by、
updated_at、deleted_at（软删除）。本单无金额字段（金额以分存整数，不适用）。
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_BASE_COLS = [
    sa.Column("org_id", sa.String(length=64), nullable=False),
    sa.Column("site_id", sa.String(length=64), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_by", sa.String(length=64), nullable=True),
]


def _base_indexes(table: str) -> None:
    op.create_index(op.f(f"ix_{table}_org_id"), table, ["org_id"])
    op.create_index(op.f(f"ix_{table}_site_id"), table, ["site_id"])


def _drop_base_indexes(table: str) -> None:
    op.drop_index(op.f(f"ix_{table}_site_id"), table_name=table)
    op.drop_index(op.f(f"ix_{table}_org_id"), table_name=table)


def upgrade() -> None:
    op.create_table(
        "crm_enterprises",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("street_code", sa.String(length=32), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=False),
        sa.Column("contact_phone", sa.String(length=40), nullable=False),
        sa.Column("business_scope", sa.Text(), nullable=False),
        sa.Column("street_geo_status", sa.String(length=24), nullable=False),
        sa.Column("street_geo_marked_at", sa.DateTime(timezone=True), nullable=True),
        *_BASE_COLS,
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_crm_enterprises_name"), "crm_enterprises", ["name"])
    _base_indexes("crm_enterprises")

    op.create_table(
        "enterprise_change_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("enterprise_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_by", sa.String(length=64), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("diff", JSONB(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.String(length=64), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        *_BASE_COLS,
        sa.CheckConstraint(
            "status IN ('pending','approved','partially_approved','rejected')",
            name="ck_ecr_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_enterprise_change_requests_enterprise_id"), "enterprise_change_requests", ["enterprise_id"])
    op.create_index(op.f("ix_enterprise_change_requests_submitted_at"), "enterprise_change_requests", ["submitted_at"])
    op.create_index(op.f("ix_enterprise_change_requests_status"), "enterprise_change_requests", ["status"])
    _base_indexes("enterprise_change_requests")

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("object_type", sa.String(length=64), nullable=False),
        sa.Column("object_id", sa.Uuid(), nullable=False),
        sa.Column("detail", JSONB(), nullable=False),
        *_BASE_COLS,
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_logs_actor_id"), "audit_logs", ["actor_id"])
    op.create_index(op.f("ix_audit_logs_action"), "audit_logs", ["action"])
    op.create_index(op.f("ix_audit_logs_object_id"), "audit_logs", ["object_id"])
    _base_indexes("audit_logs")

    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        *_BASE_COLS,
        sa.CheckConstraint("status IN ('pending','dispatched')", name="ck_outbox_status"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_outbox_events_event_type"), "outbox_events", ["event_type"])
    _base_indexes("outbox_events")

    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        *_BASE_COLS,
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )
    op.create_index(op.f("ix_permissions_code"), "permissions", ["code"])
    _base_indexes("permissions")

    op.create_table(
        "role_permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("role_code", sa.String(length=64), nullable=False),
        sa.Column("permission_code", sa.String(length=64), nullable=False),
        *_BASE_COLS,
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("role_code", "permission_code", name="uq_role_permissions_role_perm"),
    )
    op.create_index(op.f("ix_role_permissions_role_code"), "role_permissions", ["role_code"])
    op.create_index(op.f("ix_role_permissions_permission_code"), "role_permissions", ["permission_code"])
    _base_indexes("role_permissions")

    op.create_table(
        "user_roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("role_code", sa.String(length=64), nullable=False),
        *_BASE_COLS,
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_user_roles_user_id"), "user_roles", ["user_id"])
    op.create_index(op.f("ix_user_roles_role_code"), "user_roles", ["role_code"])
    _base_indexes("user_roles")


def downgrade() -> None:
    _drop_base_indexes("user_roles")
    op.drop_index(op.f("ix_user_roles_user_id"), table_name="user_roles")
    op.drop_index(op.f("ix_user_roles_role_code"), table_name="user_roles")
    op.drop_table("user_roles")

    _drop_base_indexes("role_permissions")
    op.drop_index(op.f("ix_role_permissions_permission_code"), table_name="role_permissions")
    op.drop_index(op.f("ix_role_permissions_role_code"), table_name="role_permissions")
    op.drop_table("role_permissions")

    _drop_base_indexes("permissions")
    op.drop_index(op.f("ix_permissions_code"), table_name="permissions")
    op.drop_table("permissions")

    _drop_base_indexes("outbox_events")
    op.drop_index(op.f("ix_outbox_events_event_type"), table_name="outbox_events")
    op.drop_table("outbox_events")

    _drop_base_indexes("audit_logs")
    op.drop_index(op.f("ix_audit_logs_object_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_action"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_actor_id"), table_name="audit_logs")
    op.drop_table("audit_logs")

    _drop_base_indexes("enterprise_change_requests")
    op.drop_index(op.f("ix_enterprise_change_requests_status"), table_name="enterprise_change_requests")
    op.drop_index(op.f("ix_enterprise_change_requests_submitted_at"), table_name="enterprise_change_requests")
    op.drop_index(op.f("ix_enterprise_change_requests_enterprise_id"), table_name="enterprise_change_requests")
    op.drop_table("enterprise_change_requests")

    _drop_base_indexes("crm_enterprises")
    op.drop_index(op.f("ix_crm_enterprises_name"), table_name="crm_enterprises")
    op.drop_table("crm_enterprises")
