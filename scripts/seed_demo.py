"""播种演示数据（幂等）：python -m scripts.seed_demo；重跑应输出 +0。"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import config
from app.seed import seed_demo


def main() -> None:
    engine = create_engine(config.DATABASE_URL, future=True)
    maker = sessionmaker(bind=engine, future=True)
    db = maker()
    try:
        added = seed_demo(db)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
        engine.dispose()
    print("SEED OK: " + ", ".join(f"{k}+{v}" for k, v in added.items()))


if __name__ == "__main__":
    main()
