"""S2-IAM 对接桩：调用者身份 + 权限点校验（依赖注入）。

- 调用者身份从请求头取（X-User-Id 必填，X-Org-Id / X-Site-Id 为租户头），
  不从进程环境变量判断（权限落在调用者上）；
- 权限点校验：user_roles → role_permissions → permissions（enabled）链路查询；
- 真实接入点：把 ``require_permission`` 的内部实现换成 S2-IAM 的
  get_current_user / require_permission 依赖（README 同步说明），路由代码不改。
"""
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.permission import Permission, RolePermission, UserRole
from app.models.permission import PERM_ENTERPRISE_CHANGE_REVIEW  # noqa: F401  再导出


@dataclass(frozen=True)
class AuthContext:
    user_id: str
    org_id: str
    site_id: str


def get_auth_context(
    x_org_id: str = Header(..., min_length=1, max_length=64),
    x_site_id: str = Header(default="default", max_length=64),
    x_user_id: str | None = Header(default=None, max_length=64),
) -> AuthContext:
    """调用者身份：缺 X-User-Id → 401 UNAUTHENTICATED。"""
    if not x_user_id:
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHENTICATED", "message": "缺少调用者身份请求头 X-User-Id", "data": {}},
        )
    return AuthContext(user_id=x_user_id, org_id=x_org_id, site_id=x_site_id)


def user_has_permission(db: Session, user_id: str, permission_code: str) -> bool:
    """user_roles ⋈ role_permissions ⋈ permissions(enabled) 是否命中。"""
    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_code == Permission.code)
        .join(UserRole, UserRole.role_code == RolePermission.role_code)
        .where(
            UserRole.user_id == user_id,
            Permission.code == permission_code,
            Permission.enabled.is_(True),
        )
        .limit(1)
    )
    return db.scalar(stmt) is not None


def require_permission(permission_code: str):
    """依赖工厂：调用者无该权限点 → 403 PERMISSION_DENIED。"""

    def dependency(
        auth: AuthContext = Depends(get_auth_context),
        db: Session = Depends(get_db),
    ) -> AuthContext:
        if not user_has_permission(db, auth.user_id, permission_code):
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "PERMISSION_DENIED",
                    "message": f"调用者缺少权限点 {permission_code}",
                    "data": {"permission": permission_code, "user_id": auth.user_id},
                },
            )
        return auth

    return dependency
