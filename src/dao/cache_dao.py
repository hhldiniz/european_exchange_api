import logging
from typing import Optional

import pymongo
from pymongo import IndexModel

from dao.base_dao import BaseDao
from model.cache import Cache

logger = logging.getLogger(__name__)


class CacheDao(BaseDao):
    def __init__(self):
        super().__init__()

    def insert(self, *cache: Cache):
        if len(cache) == 1:
            self.db_connection.insert(self.collection, cache[0].to_dict())
        elif len(cache) > 1:
            self.db_connection.insert_many(self.collection, [this_cache.to_dict() for this_cache in cache])
        else:
            logger.debug("Nothing to insert", extra={"collection": self.collection})

    def delete(self, *cache: Cache):
        if len(cache) == 1:
            self.db_connection.delete_one(self.collection,
                                          {"is_valid": cache[0].is_valid, "timestamp": cache[0].timestamp})
        elif len(cache) > 1:
            self.db_connection.delete_many(self.collection,
                                           {'timestamp': {"$in": [this_cache.timestamp for this_cache in cache]}})
        else:
            logger.debug("Nothing to delete", extra={"collection": self.collection})

    def update(self, *cache: Cache):
        if len(cache) == 1:
            self.db_connection.find_and_update(self.collection, {'timestamp': cache[0].timestamp},
                                               {"$set": cache[0].to_dict()})
        elif len(cache) > 1:
            for this_cache in cache:
                self.update(this_cache)
        else:
            logger.debug("Nothing to update", extra={"collection": self.collection})

    def select_one(self, ftr: dict, sort_by: [list[tuple], tuple, str, None] = None) -> Optional[Cache]:
        cache = self.db_connection.select_one(self.collection, ftr, sort_by)
        return Cache().from_dict(cache) if cache is not None else None

    def select_latest_valid(self) -> Optional[Cache]:
        return self.select_one({'is_valid': True}, ('timestamp', pymongo.DESCENDING))

    def select_many(self, ftr: dict) -> [Cache]:
        return [Cache(obj["is_valid"], obj["timestamp"]) for obj in self.db_connection.select_many(self.collection, ftr)]

    @property
    def indexes(self) -> list[IndexModel]:
        return [IndexModel([('is_valid', pymongo.ASCENDING), ('timestamp', pymongo.DESCENDING)],
                           name='is_valid_timestamp')]

    @property
    def schema(self) -> dict:
        return {
            "is_valid": {
                "type": "bool",
                "required": True,
            },
            "timestamp": {
                "type": "double",
                "unique": True,
                "required": True
            }
        }

    @property
    def collection(self) -> str:
        return "cache"
