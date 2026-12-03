"""首页与地图的企业相关缓存清除（S11）。

键规则（本包约定，README 同步说明）：
- 首页：``home:org:{org_id}:site:{site_id}:enterprise:{enterprise_id}``
- 地图：``map:org:{org_id}:site:{site_id}:enterprise:{enterprise_id}``

真实接入点：APP_CACHE_BACKEND=redis + APP_REDIS_URL 时走 RedisStore（需安装 redis 包，
未安装时 fail-fast 报 RuntimeError）；默认 memory 进程内桩，接口一致。
"""
import threading
from datetime import timedelta


class CacheStore:
    """缓存后端接口（桩基类）。"""

    def get(self, key: str) -> str | None:
        raise NotImplementedError

    def set(self, key: str, value: str, ttl_seconds: int | None = None) -> None:
        raise NotImplementedError

    def delete(self, key: str) -> bool:
        raise NotImplementedError


class MemoryCacheStore(CacheStore):
    """进程内桩缓存（默认后端，测试与演练用）。"""

    def __init__(self) -> None:
        self._data: dict[str, str] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> str | None:
        with self._lock:
            return self._data.get(key)

    def set(self, key: str, value: str, ttl_seconds: int | None = None) -> None:
        with self._lock:
            # TTL 仅做记录（memory 桩不做过期清理；接口与 Redis 对齐）
            _ = timedelta(seconds=ttl_seconds) if ttl_seconds else None
            self._data[key] = value

    def delete(self, key: str) -> bool:
        with self._lock:
            return self._data.pop(key, None) is not None


class RedisCacheStore(CacheStore):
    """Redis 后端（真实接入）。懒加载 redis 包，缺包时 fail-fast。"""

    def __init__(self, url: str) -> None:
        try:
            import redis  # noqa: PLC0415  本地可选依赖
        except ImportError as exc:  # pragma: no cover - 环境未装 redis 时
            raise RuntimeError(
                "APP_CACHE_BACKEND=redis 需要安装 redis 包（pip install redis），"
                "或把 APP_CACHE_BACKEND 改回 memory"
            ) from exc
        self._client = redis.Redis.from_url(url, decode_responses=True)

    def get(self, key: str) -> str | None:
        return self._client.get(key)

    def set(self, key: str, value: str, ttl_seconds: int | None = None) -> None:
        self._client.set(key, value, ex=ttl_seconds)

    def delete(self, key: str) -> bool:
        return bool(self._client.delete(key))


_memory_singleton: MemoryCacheStore | None = None


def get_cache_store():
    """FastAPI 依赖：按 APP_CACHE_BACKEND 选择缓存后端。"""
    from app import config

    if config.CACHE_BACKEND == "redis":
        return RedisCacheStore(config.REDIS_URL)
    global _memory_singleton  # noqa: PLW0603
    if _memory_singleton is None:
        _memory_singleton = MemoryCacheStore()
    return _memory_singleton


def enterprise_cache_keys(org_id: str, site_id: str, enterprise_id) -> list[str]:
    """首页与地图中该企业相关缓存的键（S11）。"""
    base = f"org:{org_id}:site:{site_id}:enterprise:{enterprise_id}"
    return [f"home:{base}", f"map:{base}"]


def clear_enterprise_cache(store: CacheStore, org_id: str, site_id: str, enterprise_id) -> list[str]:
    """清除该企业的首页与地图缓存，返回实际存在的被删键（不存在的键不算）。"""
    removed: list[str] = []
    for key in enterprise_cache_keys(org_id, site_id, enterprise_id):
        if store.delete(key):
            removed.append(key)
    return removed
