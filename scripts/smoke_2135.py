"""真实 uvicorn 冒烟（14 步）：先 python -m scripts.seed_demo，再启动服务后运行。

用法：APP_SMOKE_BASE_URL=http://127.0.0.1:8326 python -m scripts.smoke_2135
"""
import os

import httpx

from app.seed import DEMO_REQUESTS, _fixed_id

BASE = os.environ.get("APP_SMOKE_BASE_URL", "http://127.0.0.1:8326")
ADMIN = {"X-Org-Id": "org-demo", "X-Site-Id": "site-main", "X-User-Id": "u-admin"}
STAFF = {"X-Org-Id": "org-demo", "X-Site-Id": "site-main", "X-User-Id": "u-staff"}
BASE_PATH = "/api/admin/enterprise-change-requests"

_passed = 0


def _ok(step: int, msg: str) -> None:
    global _passed
    _passed += 1
    print(f"STEP {step} OK: {msg}")


def _rid(slug: str) -> str:
    return str(_fixed_id("ecr", slug))


def main() -> None:
    c = httpx.Client(base_url=BASE, timeout=30)

    # 1 healthz
    r = c.get("/healthz")
    assert r.status_code == 200 and r.json()["ok"] is True
    _ok(1, f"healthz 200 ok=true ({BASE})")

    # 2 列表（有权限）
    r = c.get(BASE_PATH, headers=ADMIN)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] >= 7, body
    _ok(2, f"list total={body['total']} page_size={body['page_size']}")

    # 3 无权限 403
    r = c.get(BASE_PATH, headers=STAFF)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "PERMISSION_DENIED"
    _ok(3, "staff without permission -> 403 PERMISSION_DENIED")

    # 4 缺身份 401
    r = c.get(BASE_PATH, headers={"X-Org-Id": "org-demo", "X-Site-Id": "site-main"})
    assert r.status_code == 401 and r.json()["detail"]["code"] == "UNAUTHENTICATED"
    _ok(4, "missing X-User-Id -> 401 UNAUTHENTICATED")

    # 5 企业名称筛选
    r = c.get(BASE_PATH, params={"enterprise_name": "山海"}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["total"] == 2, r.json()
    _ok(5, "filter enterprise_name=山海 -> total=2")

    # 6 状态筛选
    r = c.get(BASE_PATH, params={"status": "pending"}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["total"] == 4, r.json()
    _ok(6, "filter status=pending -> total=4")

    # 7 每页 20 条
    assert body["page_size"] == 20
    _ok(7, "default page_size=20")

    # 8 详情：diff、提交人、企业当前值
    rid01 = _rid("ecr-web-01")
    r = c.get(f"{BASE_PATH}/{rid01}", headers=ADMIN)
    assert r.status_code == 200
    d = r.json()
    assert set(d["diff"].keys()) == {"name", "street_code"}
    assert d["submitted_by"] == "u-staff"
    assert d["diff"]["name"]["stale"] is False
    _ok(8, f"detail ecr-web-01 diff={sorted(d['diff'])} submitter=u-staff")

    # 9 全部通过（含 street_code）
    r = c.post(
        f"{BASE_PATH}/{rid01}/approve",
        json={"accepted_fields": ["name", "street_code"], "reason": "两证一致，同意"},
        headers=ADMIN,
    )
    assert r.status_code == 200 and r.json()["status"] == "approved", r.text
    _ok(9, "approve ecr-web-01 both fields -> approved")

    # 10 重复审核 409
    r = c.post(f"{BASE_PATH}/{rid01}/approve", json={"accepted_fields": ["name"]}, headers=ADMIN)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "ALREADY_REVIEWED"
    _ok(10, "duplicate review -> 409 ALREADY_REVIEWED")

    # 11 部分通过
    rid02 = _rid("ecr-web-02")
    r = c.post(
        f"{BASE_PATH}/{rid02}/approve",
        json={"accepted_fields": ["address"], "reason": "电话待员工核实"},
        headers=ADMIN,
    )
    assert r.status_code == 200 and r.json()["status"] == "partially_approved", r.text
    assert r.json()["not_accepted_fields"] == ["contact_phone"]
    _ok(11, "partial approve ecr-web-02 -> partially_approved")

    # 12 驳回
    rid03 = _rid("ecr-web-03")
    r = c.post(f"{BASE_PATH}/{rid03}/reject", json={"reason": "经营范围材料不足驳回"}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["status"] == "rejected", r.text
    _ok(12, "reject ecr-web-03 -> rejected")

    # 13 预置 STALE：CRM 当前值 != old_value
    rid07 = _rid("ecr-web-07")
    r = c.post(f"{BASE_PATH}/{rid07}/approve", json={"accepted_fields": ["contact_phone"]}, headers=ADMIN)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STALE_CHANGE", r.text
    assert "刷新" in r.json()["detail"]["message"]
    _ok(13, "stale CRM value -> 409 STALE_CHANGE (refresh prompt)")

    # 14 非法 accepted_fields 422
    r = c.post(f"{BASE_PATH}/{rid07}/approve", json={"accepted_fields": ["hacker"]}, headers=ADMIN)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "INVALID_ACCEPTED_FIELDS"
    _ok(14, "unknown accepted field -> 422 INVALID_ACCEPTED_FIELDS")

    c.close()
    print(f"SMOKE OK: {_passed}/14 steps passed")


if __name__ == "__main__":
    main()
