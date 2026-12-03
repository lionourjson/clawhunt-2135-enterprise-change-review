# 企业资料变更审核 API

本仓库实现企业资料变更的管理端审核接口，使用 FastAPI、SQLAlchemy 2、Alembic 和 PostgreSQL。CRM、身份权限、首页/地图缓存均通过本地桩或可替换依赖接入；测试数据为虚构数据。

## 本单范围逐项对照

| 范围要求 | 实现位置 | 边界与验证 |
| --- | --- | --- |
| 权限点 `enterprise_change.review` | `app/models/permission.py`、`app/seed.py`、`app/services/permissions.py` | 调用者从请求头识别，经角色和权限点关联表授权；缺少身份返回 401，无权或权限禁用返回 403。 |
| `GET /api/admin/enterprise-change-requests` 按 status、企业名称、提交时间筛选，分页每页 20 条 | `app/main.py:list_change_requests` | 默认每页 20 条，超过 20 返回 422；非法状态和时间返回 422；按租户过滤。 |
| `GET /api/admin/enterprise-change-requests/{id}` 返回 diff、提交人、企业当前值 | `app/main.py:get_change_request` | 每字段返回旧值、新值、CRM 当前值及 stale 标志；跨租户、软删除或不存在返回 404。 |
| `POST /api/admin/enterprise-change-requests/{id}/approve` 支持部分通过，请求体 `{accepted_fields: [...], reason}` | `app/main.py:approve_change_request`、`app/schemas.py` | 接受字段去重；空集合或 diff 外字段返回 422。 |
| 只把被接受的字段回写到 CRM 企业记录（调用 CRM 接口 `update_enterprise_profile`，先用桩） | `app/services/crm.py` | `StubCrmClient` 更新本地 CRM 表；录制型桩测试断言部分通过时只收到被接受字段。 |
| 有字段未被接受时状态为 `partially_approved` 且 `reason` 必填 | `app/main.py:approve_change_request` | 缺少或空白原因返回 422；全字段通过时状态为 `approved`，原因可省略。 |
| `POST /api/admin/enterprise-change-requests/{id}/reject`，请求体 `{reason(5–200 字)}` | `app/main.py:reject_change_request`、`app/schemas.py` | 拒绝短于 5 字、长于 200 字或空白原因；驳回不更新 CRM。 |
| 回写前校验 CRM 中的当前值仍等于 diff 里的 `old_value`，不一致返回 409 `STALE_CHANGE`，提示员工刷新，避免覆盖其他渠道的新修改 | `app/main.py:approve_change_request` | 逐项检查所有接受字段；冲突时先返回 409，不调用更新桩。 |
| 只有 `pending` 状态可审核，重复审核返回 409 | `app/main.py:_load_request` | 已审核申请的 approve 或 reject 返回 `ALREADY_REVIEWED`。 |
| 审核结果写审计日志，并写 outbox 事件 `enterprise_change.reviewed` 供通知类工单使用 | `app/main.py:_write_review_audit`、`app/models/audit_log.py`、`app/models/outbox_event.py` | 通过和驳回均在同一数据库事务中写入；失败的 stale 尝试不记录成功审核。 |
| 通过后清除首页与地图中该企业相关缓存 | `app/services/cache.py`、`app/main.py:approve_change_request` | 全部和部分通过均删除对应企业缓存键；默认使用内存桩。 |
| 若 `street_code` 被修改，则把该企业的街道落点标记为待重新计算 | `app/main.py:approve_change_request`、`app/models/crm_enterprise.py` | 仅接受并成功回写 `street_code` 后标记 `pending_recompute` 并记录时间；未接受或驳回不标记。 |

## 验收标准

1. pytest 覆盖全部通过、部分通过、驳回、重复审核 409、CRM 值已变化 409，全部通过

2. 部分通过时 CRM 桩只收到 accepted_fields 中的字段（测试断言）

3. street_code 变更通过后，该企业落点被标记为待重新计算（测试断言）

## 接口与身份

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/admin/enterprise-change-requests` | 状态、企业名称、提交时间筛选及分页。 |
| GET | `/api/admin/enterprise-change-requests/{id}` | 申请差异、提交人、企业当前值。 |
| POST | `/api/admin/enterprise-change-requests/{id}/approve` | 全部或部分通过。 |
| POST | `/api/admin/enterprise-change-requests/{id}/reject` | 驳回申请。 |

调用头：`X-Org-Id` 和 `X-User-Id` 必填，`X-Site-Id` 缺省为 `default`。`docs/openapi_snippet.json` 是从应用生成的接口片段。

## 数据与依赖对接

七张表为企业记录、变更申请、审计日志、outbox 事件、权限点、角色权限和用户角色。业务表使用 UUID、租户字段、创建/更新信息及软删除字段。本单没有金额字段。

- CRM：`app/services/crm.py:get_crm_client` 提供本地桩；接入 CRM 时替换该依赖并实现读取与字段更新。
- IAM：`app/services/permissions.py:require_permission` 使用请求身份和本地权限关系表；接入 IAM 时替换其身份与授权依赖。
- 缓存：默认进程内桩；`APP_CACHE_BACKEND=redis` 时使用 Redis 接口（需安装 `redis` 并配置 `APP_REDIS_URL`）。
- 通知与地理编码：本项目写出 outbox 事件和待重算标记，投递及实际重算由下游处理。

配置从环境变量读取：`APP_DATABASE_URL`、`APP_DATABASE_ADMIN_URL`、`APP_DATABASE_TEST_URL`、`APP_DEFAULT_PAGE_SIZE`、`APP_MAX_PAGE_SIZE`、`APP_CACHE_BACKEND`、`APP_REDIS_URL`。数据库管理连接仅供测试夹具在测试数据库不存在时创建该库，不会删除数据库。

## 安装、迁移与测试

需要 Python 3.11 或更高版本、PostgreSQL 16，以及 `requirements.txt` 中的依赖。先设置三个数据库环境变量，指向专用开发库、管理库和专用测试库。不要把生产数据库作为测试库。

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m pytest -q
```

Windows 虚拟环境解释器路径为 `.venv/Scripts/python.exe`。pytest 会在测试数据库不存在时创建数据库并执行 Alembic 迁移；每条测试使用事务隔离并回滚数据。也可用 `python -m scripts.export_openapi` 重新生成 OpenAPI 片段。

## 本轮验证记录

本轮在 Python 3.14.3、FastAPI 0.135.1、SQLAlchemy 2.0.48、Alembic 1.16.5、psycopg 3.2.10、pytest 9.0.2 与 PostgreSQL 测试库上执行：

```text
60 passed, 2 warnings in 1.09s
```

两条警告分别来自 Alembic 未配置 `path_separator` 的弃用提示，以及 Starlette 对当前 httpx 测试客户端集成的弃用提示。本轮也运行了 OpenAPI 导出，生成 4 个管理接口和 7 个 schema。未在本轮运行 HTTP 冒烟脚本。
