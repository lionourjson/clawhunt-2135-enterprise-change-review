"""删并重建开发库与测试库（只用于本包演练/验收；数据全部可再生成）。

用法：python -m scripts.reset_dbs
库名取自 APP_DATABASE_URL / APP_DATABASE_TEST_URL（默认 ecr_2135 / ecr_2135_test）。
"""
import os

from sqlalchemy import create_engine, text

from app.config import DATABASE_ADMIN_URL


def _dbname(url: str) -> str:
    return url.rsplit("/", 1)[1]


def _recreate(admin_url: str, dbname: str) -> None:
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'drop database if exists "{dbname}" with (force)'))
        conn.execute(text(f'create database "{dbname}"'))
    admin.dispose()
    print(f"recreated database: {dbname}")


def main() -> None:
    from app.config import DATABASE_URL

    test_url = os.environ.get(
        "APP_DATABASE_TEST_URL",
        "postgresql+psycopg://postgres@127.0.0.1:5432/ecr_2135_test",
    )
    _recreate(DATABASE_ADMIN_URL, _dbname(DATABASE_URL))
    _recreate(DATABASE_ADMIN_URL, _dbname(test_url))
    print("RESET_DBS_DONE")


if __name__ == "__main__":
    main()
