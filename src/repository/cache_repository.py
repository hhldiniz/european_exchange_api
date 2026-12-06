from datetime import datetime, timedelta

from dao.cache_dao import CacheDao
from model.cache import Cache

CACHE_TTL = timedelta(hours=1)


class CacheRepository:
    def __init__(self):
        self._cache_dao = CacheDao()

    @staticmethod
    def is_expired(cache: Cache, now: datetime = None) -> bool:
        now = now or datetime.now()
        return now.timestamp() - cache.timestamp > CACHE_TTL.total_seconds()

    def get_valid_cache(self) -> Cache:
        """Returns the most recent cache entry. `is_valid` is False when there is no cache yet or it has expired."""
        last_available_cache = self._cache_dao.select_latest_valid()
        if last_available_cache is None:
            return Cache(is_valid=False)
        if self.is_expired(last_available_cache):
            last_available_cache.is_valid = False
            self._cache_dao.update(last_available_cache)
        return last_available_cache

    def update_cache(self) -> Cache:
        cache = Cache()
        self._cache_dao.insert(cache)
        return cache
