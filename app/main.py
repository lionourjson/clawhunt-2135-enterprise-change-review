"""#2135 员工确认企业资料变更接口（工作台 admin，权限点 enterprise_change.review）。

四个接口（工单【交付物】D1）：
- GET    /api/admin/enterprise-change-requests           列表：status / 企业名称 / 提交时间筛选，每页 20 条
- GET    /api/admin/enterprise-change-requests/{id}      详情：diff、提交人、企业当前值
- POST   /api/admin/enterprise-change-requests/{id}/approve  审核通过（支持部分通过，回写 CRM）
- POST   /api/admin/enterprise-change-requests/{id}/reject   驳回（reason 5–200 字）

租户约定：org_id / site_id / 调用者从请求头读（X-Org-Id / X-Site-Id / X-User-Id），
不在 URL 或 body 里传租户字段，避免越权。
"""
import uuid

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config, schemas
from app.db import get_db
from app.models import (
    ALL_STATUSES,
    AuditLog,
    CrmEnterprise,
    EnterpriseChangeRequest,
    GEO_PENDING_RECOMPUTE,
    PERM_ENTERPRISE_CHANGE_REVIEW,
    STATUS_APPROVED,
    STATUS_PARTIALLY_APPROVED,
    STATUS_PENDING,
    STATUS_REJECTED,
    OutboxEvent,
)
from app.models.base import new_uuid, soft_delete_filter, utcnow
from app.services.cache import CacheStore, clear_enterprise_cache, get_cache_store
from app.services.crm import CrmClient, get_crm_client
from app.services.permissions import AuthContext, require_permission

app = FastAPI(
    title="会员空间平台 · 员工确认企业资料变更接口（#2135）",
    description="部分通过、回写 CRM 与冲突检测；权限点 enterprise_change.review",
)

EVENT_ENTERPRISE_CHANGE_REVIEWED = "enterprise_change.reviewed"
ACTION_APPROVE = "enterprise_change.approve"
ACTION_REJECT = "enterprise_change.reject"


def _err(status_code: int, code: str, message: str, data: dict | None = None) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message, "data": data or {}})


def _load_request(
    db: Session, org_id: str, site_id: str, request_id: uuid.UUID, require_pending: bool = False
) -> EnterpriseChangeRequest:
    ecr = db.scalar(
        select(EnterpriseChangeRequest).where(
            EnterpriseChangeRequest.id == request_id,
            EnterpriseChangeRequest.org_id == org_id,
            EnterpriseChangeRequest.site_id == site_id,
            soft_delete_filter(EnterpriseChangeRequest),
        )
    )
    if ecr is None:
        raise _err(404, "REQUEST_NOT_FOUND", "变更申请不存在（或不在当前租户内）")
    if require_pending and ecr.status != STATUS_PENDING:
        raise _err(
            409,
            "ALREADY_REVIEWED",
            f"只有 pending 状态可审核，该申请当前状态为 {ecr.status}（重复审核）",
            {"request_id": str(request_id), "status": ecr.status},
        )
    return ecr


def _write_review_audit(
    db: Session,
    auth: AuthContext,
    ecr: EnterpriseChangeRequest,
    action: str,
    result: str,
    extra: dict,
) -> None:
    """S10：审核结果写审计日志 + outbox 事件（供通知类工单使用）。"""
    db.add(
        AuditLog(
            id=new_uuid(),
            org_id=auth.org_id,
            site_id=auth.site_id,
            created_by=auth.user_id,
            actor_id=auth.user_id,
            action=action,
            object_type="enterprise_change_request",
            object_id=ecr.id,
            detail={"result": result, **extra},
        )
    )
    db.add(
        OutboxEvent(
            id=new_uuid(),
            org_id=auth.org_id,
            site_id=auth.site_id,
            created_by=auth.user_id,
            event_type=EVENT_ENTERPRISE_CHANGE_REVIEWED,
            payload={
                "request_id": str(ecr.id),
                "enterprise_id": str(ecr.enterprise_id),
                "org_id": auth.org_id,
                "site_id": auth.site_id,
                "result": result,
                "reviewed_by": auth.user_id,
                "reviewed_at": ecr.reviewed_at.isoformat() if ecr.reviewed_at else None,
                **extra,
            },
        )
    )


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


@app.get("/api/admin/enterprise-change-requests", response_model=schemas.RequestPage)
def list_change_requests(
    page: int = Query(1, ge=1),
    page_size: int | None = Query(None, ge=1, le=config.MAX_PAGE_SIZE),
    status: str | None = Query(None),
    enterprise_name: str | None = Query(None, max_length=200),
    submitted_from: str | None = Query(None, description="ISO 8601，如 2026-11-01T00:00:00Z"),
    submitted_to: str | None = Query(None, description="ISO 8601，如 2026-11-30T23:59:59Z"),
    auth: AuthContext = Depends(require_permission(PERM_ENTERPRISE_CHANGE_REVIEW)),
    db: Session = Depends(get_db),
) -> dict:
    """S02：按 status、企业名称、提交时间筛选，分页每页 20 条，按提交时间倒序。"""
    from datetime import datetime as _dt

    if status is not None and status not in ALL_STATUSES:
        raise _err(422, "INVALID_STATUS", f"status 只允许 {', '.join(ALL_STATUSES)}", {"status": status})

    size = page_size if page_size is not None else config.DEFAULT_PAGE_SIZE
    if size > config.MAX_PAGE_SIZE:
        size = config.MAX_PAGE_SIZE

    cond = [
        EnterpriseChangeRequest.org_id == auth.org_id,
        EnterpriseChangeRequest.site_id == auth.site_id,
        soft_delete_filter(EnterpriseChangeRequest),
    ]
    if status is not None:
        cond.append(EnterpriseChangeRequest.status == status)
    if enterprise_name is not None and enterprise_name.strip():
        cond.append(CrmEnterprise.name.ilike(f"%{enterprise_name.strip()}%"))
    if submitted_from is not None:
        try:
            cond.append(EnterpriseChangeRequest.submitted_at >= _dt.fromisoformat(submitted_from.replace("Z", "+00:00")))
        except ValueError as exc:
            raise _err(422, "INVALID_TIME", "submitted_from 需要 ISO 8601 时间", {"value": submitted_from}) from exc
    if submitted_to is not None:
        try:
            cond.append(EnterpriseChangeRequest.submitted_at <= _dt.fromisoformat(submitted_to.replace("Z", "+00:00")))
        except ValueError as exc:
            raise _err(422, "INVALID_TIME", "submitted_to 需要 ISO 8601 时间", {"value": submitted_to}) from exc

    join_cond = CrmEnterprise.id == EnterpriseChangeRequest.enterprise_id
    total = (
        db.scalar(
            select(func.count())
            .select_from(EnterpriseChangeRequest)
            .join(CrmEnterprise, join_cond)
            .where(*cond)
        )
        or 0
    )
    rows = db.execute(
        select(EnterpriseChangeRequest, CrmEnterprise.name)
        .join(CrmEnterprise, join_cond)
        .where(*cond)
        .order_by(EnterpriseChangeRequest.submitted_at.desc(), EnterpriseChangeRequest.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    items = [
        schemas.RequestListItem(
            id=ecr.id,
            enterprise_id=ecr.enterprise_id,
            enterprise_name=name,
            status=ecr.status,
            submitted_by=ecr.submitted_by,
            submitted_at=ecr.submitted_at,
            reviewed_by=ecr.reviewed_by,
            reviewed_at=ecr.reviewed_at,
            reason=ecr.reason,
            fields=sorted((ecr.diff or {}).keys()),
        )
        for ecr, name in rows
    ]
    return {"total": total, "page": page, "page_size": size, "items": items}


@app.get("/api/admin/enterprise-change-requests/{request_id}", response_model=schemas.RequestDetail)
def get_change_request(
    request_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission(PERM_ENTERPRISE_CHANGE_REVIEW)),
    db: Session = Depends(get_db),
    crm: CrmClient = Depends(get_crm_client),
) -> schemas.RequestDetail:
    """S03：返回 diff、提交人、企业当前值（当前值经 S2-CRM 桩取，逐字段给出 stale 标记）。"""
    ecr = _load_request(db, auth.org_id, auth.site_id, request_id)
    current = crm.get_enterprise_profile(db, auth.org_id, auth.site_id, ecr.enterprise_id)
    if current is None:
        raise _err(404, "ENTERPRISE_NOT_FOUND", "CRM 企业记录不存在（或已删除）")
    diff_out: dict[str, schemas.FieldDiff] = {}
    for field, entry in (ecr.diff or {}).items():
        old_value = entry.get("old_value")
        current_value = current.get(field)
        diff_out[field] = schemas.FieldDiff(
            old_value=old_value,
            new_value=entry.get("new_value"),
            current_value=current_value,
            stale=current_value != old_value,
        )
    return schemas.RequestDetail(
        id=ecr.id,
        enterprise_id=ecr.enterprise_id,
        enterprise_name=current.get("name", ""),
        status=ecr.status,
        submitted_by=ecr.submitted_by,
        submitted_at=ecr.submitted_at,
        reviewed_by=ecr.reviewed_by,
        reviewed_at=ecr.reviewed_at,
        reason=ecr.reason,
        diff=diff_out,
    )


@app.post(
    "/api/admin/enterprise-change-requests/{request_id}/approve",
    response_model=schemas.ApproveOut,
)
def approve_change_request(
    request_id: uuid.UUID,
    payload: schemas.ApproveIn,
    auth: AuthContext = Depends(require_permission(PERM_ENTERPRISE_CHANGE_REVIEW)),
    db: Session = Depends(get_db),
    crm: CrmClient = Depends(get_crm_client),
    cache: CacheStore = Depends(get_cache_store),
) -> schemas.ApproveOut:
    """S04–S06 / S08 / S11 / S12：部分通过，回写 CRM，冲突检测，清缓存，落点标记。"""
    ecr = _load_request(db, auth.org_id, auth.site_id, request_id, require_pending=True)
    diff = ecr.diff or {}
    diff_fields = list(diff.keys())

    accepted: list[str] = []
    for field in payload.accepted_fields:
        if field not in accepted:
            accepted.append(field)
    unknown = [f for f in accepted if f not in diff]
    if unknown:
        raise _err(
            422,
            "INVALID_ACCEPTED_FIELDS",
            "accepted_fields 含 diff 之外的字段",
            {"unknown_fields": unknown, "diff_fields": sorted(diff_fields)},
        )
    if not accepted:
        raise _err(422, "EMPTY_ACCEPTED_FIELDS", "accepted_fields 至少接受 1 个字段")
    not_accepted = [f for f in diff_fields if f not in accepted]

    reason = (payload.reason or "").strip() or None
    if not_accepted and reason is None:
        raise _err(
            422,
            "REASON_REQUIRED",
            "有字段未被接受（部分通过）时 reason 必填",
            {"not_accepted_fields": not_accepted},
        )
    if reason is not None and len(reason) > 200:
        raise _err(422, "REASON_LENGTH", "reason 最长 200 字", {"length": len(reason)})

    # S08：回写前校验 CRM 当前值仍等于 diff.old_value，避免覆盖其他渠道的新修改
    current = crm.get_enterprise_profile(db, auth.org_id, auth.site_id, ecr.enterprise_id)
    if current is None:
        raise _err(404, "ENTERPRISE_NOT_FOUND", "CRM 企业记录不存在（或已删除）")
    stale_fields = [f for f in accepted if current.get(f) != diff[f]["old_value"]]
    if stale_fields:
        raise _err(
            409,
            "STALE_CHANGE",
            "CRM 当前值已变化，请刷新后重试，避免覆盖其他渠道的新修改",
            {"stale_fields": stale_fields},
        )

    # S05：只把被接受的字段回写到 CRM（update_enterprise_profile 桩）
    fields_to_write = {f: diff[f]["new_value"] for f in accepted}
    written = crm.update_enterprise_profile(
        db, auth.org_id, auth.site_id, ecr.enterprise_id, fields_to_write, updated_by=auth.user_id
    )
    if not written:
        raise _err(404, "ENTERPRISE_NOT_FOUND", "CRM 企业记录不存在（或已删除）")

    result_status = STATUS_APPROVED if not not_accepted else STATUS_PARTIALLY_APPROVED
    ecr.status = result_status
    ecr.reason = reason
    ecr.reviewed_by = auth.user_id
    ecr.reviewed_at = utcnow()

    _write_review_audit(
        db,
        auth,
        ecr,
        action=ACTION_APPROVE,
        result=result_status,
        extra={
            "accepted_fields": accepted,
            "not_accepted_fields": not_accepted,
            "written_fields": sorted(fields_to_write.keys()),
            "reason": reason,
        },
    )

    # S12：street_code 被审核通过修改 → 街道落点标记为待重新计算
    if "street_code" in accepted:
        ent = db.scalar(
            select(CrmEnterprise).where(
                CrmEnterprise.id == ecr.enterprise_id,
                CrmEnterprise.org_id == auth.org_id,
                CrmEnterprise.site_id == auth.site_id,
                soft_delete_filter(CrmEnterprise),
            )
        )
        if ent is not None:
            ent.street_geo_status = GEO_PENDING_RECOMPUTE
            ent.street_geo_marked_at = utcnow()

    # S11：通过后清除首页与地图中该企业相关缓存
    clear_enterprise_cache(cache, auth.org_id, auth.site_id, ecr.enterprise_id)

    db.flush()
    return schemas.ApproveOut(
        id=ecr.id,
        enterprise_id=ecr.enterprise_id,
        status=ecr.status,
        accepted_fields=accepted,
        not_accepted_fields=not_accepted,
        reviewed_by=auth.user_id,
        reviewed_at=ecr.reviewed_at,
    )


@app.post(
    "/api/admin/enterprise-change-requests/{request_id}/reject",
    response_model=schemas.RejectOut,
)
def reject_change_request(
    request_id: uuid.UUID,
    payload: schemas.RejectIn,
    auth: AuthContext = Depends(require_permission(PERM_ENTERPRISE_CHANGE_REVIEW)),
    db: Session = Depends(get_db),
) -> schemas.RejectOut:
    """S07 / S09 / S10：驳回，reason 5–200 字；驳回不回写 CRM、不清缓存。"""
    ecr = _load_request(db, auth.org_id, auth.site_id, request_id, require_pending=True)
    reason = payload.reason.strip()
    if len(reason) < 5 or len(reason) > 200:
        raise _err(422, "REASON_LENGTH", "reason 需要介于 5–200 字之间", {"length": len(reason)})

    ecr.status = STATUS_REJECTED
    ecr.reason = reason
    ecr.reviewed_by = auth.user_id
    ecr.reviewed_at = utcnow()

    _write_review_audit(db, auth, ecr, action=ACTION_REJECT, result=STATUS_REJECTED, extra={"reason": reason})

    db.flush()
    return schemas.RejectOut(
        id=ecr.id,
        enterprise_id=ecr.enterprise_id,
        status=ecr.status,
        reason=ecr.reason,
        reviewed_by=auth.user_id,
        reviewed_at=ecr.reviewed_at,
    )
