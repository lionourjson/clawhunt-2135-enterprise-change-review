"""pytest fixture：连真实 PostgreSQL 16。

- 测试库 APP_DATABASE_TEST_URL（默认 postgresql+psycopg://postgres@127.0.0.1:5432/ecr_2135_test）
  不存在时用 APP_DATABASE_ADMIN_URL 自动创建；
- 测试库 schema 用 ``alembic upgrade head`` 建立（迁移与模型不漂移，不用 create_all）；
- 每个用例在事务内跑、结束回滚，互相独立；
- ctx fixture 让 DB 会话与 TestClient 共享同一连接/事务：先造数据再调接口，彼此可见；
- get_db 换成测试会话、get_cache_store 换成每用例独立的 MemoryCacheStore；
  get_crm_client 默认不覆盖（StubCrmClient），需要断言调用参数的用例自行覆盖 RecordingCrmStub。
"""
import os
import pathlib
from collections.abc import Generator
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app import db as app_db
from app.config import DATABASE_ADMIN_URL
from app.seed import seed_baseline
from app.services.cache import MemoryCacheStore, get_cache_store

PKG_ROOT = pathlib.Path(__file__).resolve().parent.parent

TEST_DB_URL = os.environ.get(
    "APP_DATABASE_TEST_URL",
    "postgresql+psycopg://postgres@127.0.0.1:5432/ecr_2135_test",
)


def _ensure_test_db(admin_url: str, test_url: str) -> None:
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    dbname = test_url.rsplit("/", 1)[1]
    with admin.connect() as conn:
        exists = conn.execute(
            text("select 1 from pg_database where datname = :d"), {"d": dbname}
        ).scalar()
        if not exists:
            conn.execute(text(f'create database "{dbname}"'))
    admin.dispose()


def _migrate_test_db(test_url: str) -> None:
    """用 alembic upgrade head 建测试库 schema（cwd 无关）。"""
    cfg = Config(str(PKG_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(PKG_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", test_url)
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
def pg_engine() -> Generator[Engine, None, None]:
    _ensure_test_db(DATABASE_ADMIN_URL, TEST_DB_URL)
    _migrate_test_db(TEST_DB_URL)
    engine = create_engine(TEST_DB_URL, future=True)
    yield engine
    engine.dispose()


@pytest.fixture()
def cache_store() -> MemoryCacheStore:
    return MemoryCacheStore()


@pytest.fixture()
def ctx(pg_engine: Engine, cache_store: MemoryCacheStore) -> Generator[SimpleNamespace, None, None]:
    """同一事务内的 session + TestClient（.session / .client / .cache）。"""
    maker = sessionmaker(
        bind=pg_engine,
        autoflush=False,
        expire_on_commit=False,
        future=True,
        # 官方测试模式：session 挂到外部事务上时用 SAVEPOINT，
        # 端点异常时的 session.rollback() 只退 savepoint，不动外层事务。
        join_transaction_mode="create_savepoint",
    )
    conn = pg_engine.connect()
    trans = conn.begin()
    session = maker(bind=conn)
    seed_baseline(session)

    def override_get_db():
        # 测试里不做请求级 commit（会把外层事务一起提交），也不做请求级 rollback
        # （rollback 会连种子数据一起退掉）；只 flush，本用例所有写入留在同一事务内，
        # 结束时统一 trans.rollback()。
        try:
            yield session
            session.flush()
        finally:
            pass

    from fastapi.testclient import TestClient

    from app.main import app

    app.dependency_overrides[app_db.get_db] = override_get_db
    app.dependency_overrides[get_cache_store] = lambda: cache_store
    with TestClient(app) as c:
        yield SimpleNamespace(client=c, session=session, cache=cache_store)
    app.dependency_overrides.clear()
    session.close()
    trans.rollback()
    conn.close()


HEADERS = {"X-Org-Id": "org-a", "X-Site-Id": "site-1", "X-User-Id": "u-admin"}
STAFF_HEADERS = {"X-Org-Id": "org-a", "X-Site-Id": "site-1", "X-User-Id": "u-staff"}
