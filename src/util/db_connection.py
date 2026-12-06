import logging
import sys

import pymongo
from pymongo import IndexModel
from pymongo.database import Database
from pymongo.results import InsertOneResult, InsertManyResult, UpdateResult, DeleteResult

from util.providers.database_provider import get_provider
from util.singleton import Singleton

logger = logging.getLogger(__name__)


class DatabaseConnection(metaclass=Singleton):
    def __init__(self):
        self.__database: Database = get_provider().get_database()

    @staticmethod
    def _normalize_sort(sort_by: [list[tuple], tuple, str, None]) -> [list[tuple], None]:
        """Converts the accepted sort formats into the list of (key, direction) pairs expected by pymongo."""
        if sort_by is None:
            return None
        if isinstance(sort_by, str):
            return [(sort_by, 1)]
        if isinstance(sort_by, tuple):
            return [sort_by]
        return list(sort_by)

    def insert(self, collection: str, data: dict) -> InsertOneResult:
        logger.debug("Inserting one document", extra={"collection": collection})
        return self.__database.get_collection(collection).insert_one(data)

    def insert_many(self, collection: str, data: [dict]) -> InsertManyResult:
        logger.debug("Inserting documents", extra={"collection": collection, "count": len(data)})
        return self.__database.get_collection(collection).insert_many(data)

    def update_one(self, collection: str, condition: dict, data: dict) -> UpdateResult:
        logger.debug("Replacing one document", extra={"collection": collection, "filter": condition})
        return self.__database.get_collection(collection).replace_one(condition, data)

    def update_many(self, collection: str, condition: dict, data: dict) -> UpdateResult:
        logger.debug("Updating documents", extra={"collection": collection, "filter": condition})
        return self.__database.get_collection(collection).update_many(condition, data)

    def delete_one(self, collection: str, ftr: dict) -> DeleteResult:
        logger.debug("Deleting one document", extra={"collection": collection, "filter": ftr})
        return self.__database.get_collection(collection).delete_one(ftr)

    def delete_many(self, collection: str, ftr: dict) -> DeleteResult:
        logger.debug("Deleting documents", extra={"collection": collection, "filter": ftr})
        return self.__database.get_collection(collection).delete_many(ftr)

    def select_one(self, collection: str, ftr: dict, sort_by: [list[tuple], tuple, str, None] = None,
                   projection: dict = None) -> [dict, None]:
        logger.debug("Finding one document", extra={"collection": collection, "filter": ftr, "sort_by": sort_by})
        result = self.__database.get_collection(collection).find_one(ftr, projection,
                                                                     sort=self._normalize_sort(sort_by))
        if result is None:
            logger.debug("No document found", extra={"collection": collection, "filter": ftr})
        return result

    def select_many(self, collection: str, ftr: dict, projection: dict = None) -> [dict]:
        logger.debug("Finding documents", extra={"collection": collection, "filter": ftr})
        return self.__database.get_collection(collection).find(ftr, projection)

    def create_indexes(self, collection: str, indexes: list[IndexModel]) -> list[str]:
        logger.debug("Creating indexes", extra={"collection": collection})
        return self.__database.get_collection(collection).create_indexes(indexes)

    def create_collection(self, collection: str, **kwargs):
        logger.debug("Creating collection", extra={"collection": collection})
        self.__database.create_collection(collection, **kwargs)

    def run_command(self, command: dict):
        # sys._getframe is O(1); inspect.stack() reads the source of every frame on the stack
        caller_name = sys._getframe(1).f_code.co_name
        logger.debug("Running database command", extra={"caller": caller_name})
        return self.__database.command(command)

    def find_and_update(self, collection: str, condition: dict, data: dict):
        logger.debug("Finding and updating one document", extra={"collection": collection, "filter": condition})
        return self.__database.get_collection(collection).find_one_and_update(condition, data)

    def ping(self, timeout_seconds: float = 2.0) -> None:
        """Raises a pymongo error when the database does not answer within `timeout_seconds`."""
        with pymongo.timeout(timeout_seconds):
            self.__database.command("ping")
