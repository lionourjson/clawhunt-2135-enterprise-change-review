"""Pydantic 出入参模型。

本单无金额字段（约定「金额以分存整数」在本单不适用，README 明示）。
错误统一用 HTTPException 的 detail：{"code": ..., "message": ..., "data": {...}}。
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ApproveIn(BaseModel):
    """POST …/approve 请求体：{accepted_fields: [...], reason}。"""

    accepted_fields: list[str] = Field(description="接受变更的字段名列表（diff 的键子集）")
    reason: str | None = Field(default=None, max_length=1000, description="审核意见；部分通过时必填")


class RejectIn(BaseModel):
    """POST …/reject 请求体：{reason}，5–200 字。"""

    reason: str = Field(min_length=1, max_length=1000, description="驳回理由，5–200 字")


class FieldDiff(BaseModel):
    """详情里的逐字段 diff：旧值 / 新值 / CRM 当前值 / 是否已过期。"""

    old_value: str
    new_value: str
    current_value: str | None
    stale: bool


class RequestDetail(BaseModel):
    """GET …/{id}：diff、提交人、企业当前值。"""

    id: uuid.UUID
    enterprise_id: uuid.UUID
    enterprise_name: str
    status: str
    submitted_by: str
    submitted_at: datetime
    reviewed_by: str | None
    reviewed_at: datetime | None
    reason: str | None
    diff: dict[str, FieldDiff]


class RequestListItem(BaseModel):
    """GET 列表行：不含 diff 明细（字段名列表代替），详情接口看 diff。"""

    id: uuid.UUID
    enterprise_id: uuid.UUID
    enterprise_name: str
    status: str
    submitted_by: str
    submitted_at: datetime
    reviewed_by: str | None
    reviewed_at: datetime | None
    reason: str | None
    fields: list[str]


class RequestPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[RequestListItem]


class ApproveOut(BaseModel):
    """approve 响应：结果与回写字段。"""

    id: uuid.UUID
    enterprise_id: uuid.UUID
    status: str
    accepted_fields: list[str]
    not_accepted_fields: list[str]
    reviewed_by: str
    reviewed_at: datetime


class RejectOut(BaseModel):
    id: uuid.UUID
    enterprise_id: uuid.UUID
    status: str
    reason: str
    reviewed_by: str
    reviewed_at: datetime
