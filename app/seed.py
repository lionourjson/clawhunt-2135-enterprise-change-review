"""种子：权限点注册（幂等）+ 演示数据（全部虚构）。

- seed_baseline：permissions / role_permissions / user_roles（S2-IAM 桩的最小实现）；
- seed_demo：3 家虚构企业 + 7 条变更申请（覆盖 pending / approved / partially_approved /
  rejected / 预置 stale 各情形，供冒烟演练）。

幂等性：所有行的主键用 uuid5（namespace + 确定性 slug）生成，先查后插，重跑 +0。
"""
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CrmEnterprise,
    EnterpriseChangeRequest,
    GEO_OK,
    PERM_ENTERPRISE_CHANGE_REVIEW,
    Permission,
    RolePermission,
    STATUS_APPROVED,
    STATUS_PENDING,
    STATUS_PARTIALLY_APPROVED,
    STATUS_REJECTED,
    UserRole,
)
from app.models.base import utcnow

SEED_NS = uuid.UUID("6f1f2d35-2135-4a65-b8e2-0c1a7f5e2135")
SEED_ORG = "system"
SEED_SITE = "system"
DEMO_ORG = "org-demo"
DEMO_SITE = "site-main"

# 权限点注册表（工单交付物 D2）：本单权限点 enterprise_change.review
PERMISSIONS: list[tuple[str, str]] = [
    (PERM_ENTERPRISE_CHANGE_REVIEW, "员工确认企业资料变更（审核）"),
]
ROLE_PERMISSIONS: list[tuple[str, str]] = [
    ("admin_reviewer", PERM_ENTERPRISE_CHANGE_REVIEW),
]
USER_ROLES: list[tuple[str, str]] = [
    ("u-admin", "admin_reviewer"),
    ("u-staff", "staff"),
]

# 虚构企业（名称/地址/电话/范围均为编造，不对应任何真实主体）
DEMO_ENTERPRISES: list[dict] = [
    {
        "slug": "huanyu",
        "name": "环宇智联科技（杭州）有限公司",
        "street_code": "ST0101",
        "address": "杭州市西湖区文一西路 100 号虚构大厦 8 层",
        "contact_phone": "0571-0000000",
        "business_scope": "软件开发；信息系统集成服务",
    },
    {
        "slug": "shanhai",
        "name": "山海供应链管理有限公司",
        "street_code": "ST0102",
        "address": "宁波市鄞州区虚构路 9 号",
        "contact_phone": "0574-0000000",
        "business_scope": "供应链管理服务",
    },
    {
        "slug": "yunqi",
        "name": "云栖文创工作室",
        "street_code": "ST0103",
        "address": "杭州市西湖区虚构巷 3 号",
        "contact_phone": "0571-0000001",
        "business_scope": "文创设计服务",
    },
]

# 虚构变更申请：07 条覆盖各状态；ecr-web-07 的 old_value 故意与 CRM 当前值不一致（预置 STALE 演练）
DEMO_REQUESTS: list[dict] = [
    {
        "slug": "ecr-web-01",
        "enterprise": "huanyu",
        "submitted_by": "u-staff",
        "status": STATUS_PENDING,
        "days_ago": 1,
        "diff": {
            "name": {"old_value": "环宇智联科技（杭州）有限公司", "new_value": "环宇智联科技（杭州）股份有限公司"},
            "street_code": {"old_value": "ST0101", "new_value": "ST0104"},
        },
    },
    {
        "slug": "ecr-web-02",
        "enterprise": "shanhai",
        "submitted_by": "u-staff",
        "status": STATUS_PENDING,
        "days_ago": 2,
        "diff": {
            "address": {"old_value": "宁波市鄞州区虚构路 9 号", "new_value": "宁波市鄞州区虚构路 18 号"},
            "contact_phone": {"old_value": "0574-0000000", "new_value": "0574-0000009"},
        },
    },
    {
        "slug": "ecr-web-03",
        "enterprise": "yunqi",
        "submitted_by": "u-staff",
        "status": STATUS_PENDING,
        "days_ago": 3,
        "diff": {
            "business_scope": {"old_value": "文创设计服务", "new_value": "文创设计服务；会展服务"},
        },
    },
    {
        "slug": "ecr-web-07",
        "enterprise": "yunqi",
        "submitted_by": "u-staff",
        "status": STATUS_PENDING,
        "days_ago": 4,
        "stale": True,
        "diff": {
            "contact_phone": {"old_value": "0571-9999999", "new_value": "0571-0000008"},
        },
    },
    {
        "slug": "ecr-web-04",
        "enterprise": "shanhai",
        "submitted_by": "u-staff",
        "status": STATUS_APPROVED,
        "days_ago": 5,
        "diff": {
            "name": {"old_value": "山海供应链管理有限公司", "new_value": "山海供应链管理股份有限公司"},
        },
        "reason": "两证一致，予以通过",
        "reviewed_by": "u-admin",
    },
    {
        "slug": "ecr-web-05",
        "enterprise": "huanyu",
        "submitted_by": "u-staff",
        "status": STATUS_REJECTED,
        "days_ago": 6,
        "diff": {
            "street_code": {"old_value": "ST0101", "new_value": "ST0199"},
        },
        "reason": "变更依据材料不足，请补充后重新提交",
        "reviewed_by": "u-admin",
    },
    {
        "slug": "ecr-web-06",
        "enterprise": "yunqi",
        "submitted_by": "u-staff",
        "status": STATUS_PARTIALLY_APPROVED,
        "days_ago": 7,
        "diff": {
            "address": {"old_value": "杭州市西湖区虚构巷 3 号", "new_value": "杭州市西湖区虚构巷 7 号"},
            "contact_phone": {"old_value": "0571-0000001", "new_value": "0571-0000002"},
        },
        "reason": "仅确认地址变更，电话待员工核实后再报",
        "reviewed_by": "u-admin",
    },
]


def _fixed_id(kind: str, slug: str) -> uuid.UUID:
    return uuid.uuid5(SEED_NS, f"{kind}:{slug}")


def seed_baseline(db: Session) -> dict:
    """权限点注册 + 角色映射 + 用户角色（幂等，返回新增计数）。"""
    added = {"permissions": 0, "role_permissions": 0, "user_roles": 0}
    for code, name in PERMISSIONS:
        if db.scalar(select(Permission).where(Permission.code == code)) is None:
            db.add(
                Permission(
                    id=_fixed_id("permission", code),
                    org_id=SEED_ORG,
                    site_id=SEED_SITE,
                    created_by="seed",
                    code=code,
                    name=name,
                    enabled=True,
                )
            )
            added["permissions"] += 1
    for role_code, perm_code in ROLE_PERMISSIONS:
        if (
            db.scalar(
                select(RolePermission).where(
                    RolePermission.role_code == role_code,
                    RolePermission.permission_code == perm_code,
                )
            )
            is None
        ):
            db.add(
                RolePermission(
                    id=_fixed_id("role_permission", f"{role_code}:{perm_code}"),
                    org_id=SEED_ORG,
                    site_id=SEED_SITE,
                    created_by="seed",
                    role_code=role_code,
                    permission_code=perm_code,
                )
            )
            added["role_permissions"] += 1
    for user_id, role_code in USER_ROLES:
        if (
            db.scalar(
                select(UserRole).where(UserRole.user_id == user_id, UserRole.role_code == role_code)
            )
            is None
        ):
            db.add(
                UserRole(
                    id=_fixed_id("user_role", f"{user_id}:{role_code}"),
                    org_id=SEED_ORG,
                    site_id=SEED_SITE,
                    created_by="seed",
                    user_id=user_id,
                    role_code=role_code,
                )
            )
            added["user_roles"] += 1
    db.flush()
    return added


def seed_demo(db: Session, org_id: str = DEMO_ORG, site_id: str = DEMO_SITE) -> dict:
    """演示数据（幂等）。返回各表新增计数。"""
    base = seed_baseline(db)
    added = {"enterprises": 0, "requests": 0, **base}
    now = utcnow()
    ent_ids: dict[str, uuid.UUID] = {}
    for spec in DEMO_ENTERPRISES:
        ent_id = _fixed_id("enterprise", spec["slug"])
        ent_ids[spec["slug"]] = ent_id
        if db.get(CrmEnterprise, ent_id) is None:
            db.add(
                CrmEnterprise(
                    id=ent_id,
                    org_id=org_id,
                    site_id=site_id,
                    created_by="seed",
                    name=spec["name"],
                    street_code=spec["street_code"],
                    address=spec["address"],
                    contact_phone=spec["contact_phone"],
                    business_scope=spec["business_scope"],
                    street_geo_status=GEO_OK,
                )
            )
            added["enterprises"] += 1
    db.flush()
    for spec in DEMO_REQUESTS:
        ecr_id = _fixed_id("ecr", spec["slug"])
        if db.get(EnterpriseChangeRequest, ecr_id) is not None:
            continue
        diff = dict(spec["diff"])
        if spec.get("stale"):
            # 预置 STALE 演练：把每个字段的 old_value 改成与 CRM 当前值不同的值
            diff = {
                k: {**v, "old_value": v["old_value"] + "（已过期）"} for k, v in diff.items()
            }
        db.add(
            EnterpriseChangeRequest(
                id=ecr_id,
                org_id=org_id,
                site_id=site_id,
                created_by=spec.get("submitted_by", "u-staff"),
                enterprise_id=ent_ids[spec["enterprise"]],
                submitted_by=spec.get("submitted_by", "u-staff"),
                submitted_at=now - timedelta(days=spec.get("days_ago", 1)),
                status=spec["status"],
                diff=diff,
                reason=spec.get("reason"),
                reviewed_by=spec.get("reviewed_by"),
                reviewed_at=now - timedelta(days=max(spec.get("days_ago", 1) - 1, 0)) if spec.get("reviewed_by") else None,
            )
        )
        added["requests"] += 1
    db.flush()
    return added
