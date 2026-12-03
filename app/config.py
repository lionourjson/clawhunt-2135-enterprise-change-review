"""配置全部从环境变量读取，不写死任何密钥或路径。见 .env.example。"""
import os


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


APP_ENV = _get("APP_ENV", "dev")

# 业务库连接串由 APP_DATABASE_URL 环境变量提供。
DATABASE_URL = _get("APP_DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:5432/ecr_2135")

# 测试库管理连接串（pytest 的 conftest 用它建库/删库），只在测试环境用
DATABASE_ADMIN_URL = _get(
    "APP_DATABASE_ADMIN_URL",
    "postgresql+psycopg://postgres@127.0.0.1:5432/postgres",
)

HOST = _get("APP_HOST", "127.0.0.1")
PORT = int(_get("APP_PORT", "8000"))

# 分页上限：本单固定「每页 20 条」（S02），DEFAULT/MAX 都是 20，可用环境变量压低做演练
DEFAULT_PAGE_SIZE = int(_get("APP_DEFAULT_PAGE_SIZE", "20"))
MAX_PAGE_SIZE = int(_get("APP_MAX_PAGE_SIZE", "20"))

# 缓存后端：memory（默认，进程内桩）| redis（真实接入点，需 REDIS_URL 且安装 redis 包）
CACHE_BACKEND = _get("APP_CACHE_BACKEND", "memory")
REDIS_URL = _get("APP_REDIS_URL", "")
