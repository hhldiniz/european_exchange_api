import inspect

import pymongo

from pymongo.database import Database
from pymongo.results import InsertOneResult, InsertManyResult, UpdateResult, DeleteResult

from util.providers.database_provider import get_provider
from util.singleton import Singleton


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
        print(f"DatabaseConnection#insert -> Inserting one object in collection {collection}")
        return self.__database.get_collection(collection).insert_one(data)

    def insert_many(self, collection: str, data: [dict]) -> InsertManyResult:
        print(f"DatabaseConnection#insert_many -> Inserting {len(data)} objects in collection {collection}")
        return self.__database.get_collection(collection).insert_many(data)

    def update_one(self, collection: str, condition: dict, data: dict) -> UpdateResult:
        print(f"DatabaseConnection#update_one -> "
              f"Updating one object in collection {collection} with condition {condition}")
        return self.__database.get_collection(collection).replace_one(condition, data)

    def update_many(self, collection: str, condition: dict, data: dict) -> UpdateResult:
        print(f"DatabaseConnection#update_many -> Updating many objects in collection "
              f"{collection} with condition {condition}")
        return self.__database.get_collection(collection).update_many(condition, data)

    def delete_one(self, collection: str, ftr: dict) -> DeleteResult:
        print(f"DatabaseConnection#delete_one -> Deleting one object from collection {collection} with filter {ftr}")
        return self.__database.get_collection(collection).delete_one(ftr)

    def delete_many(self, collection: str, ftr: dict) -> DeleteResult:
        print(f"DatabaseConnection#delete_many -> Deleting many objects from collection {collection}")
        return self.__database.get_collection(collection).delete_many(ftr)

    def select_one(self, collection: str, ftr: dict, sort_by: [list[tuple], tuple, str, None] = None) -> [dict, None]:
        print(f"DatabaseConnection#select_one -> Finding a single object with params: "
              f"collection = {collection}, filter = {ftr}, sort_by = {sort_by}")
        result = self.__database.get_collection(collection).find_one(ftr, sort=self._normalize_sort(sort_by))
        if result is None:
            print(f"DatabaseConnection#select_one -> NO RECORDS FOUND in '{collection}' with filter '{ftr}'")
        return result

    def select_many(self, collection: str, ftr: dict) -> [dict]:
        print(f"DatabaseConnection#select_many -> select_many from {collection} collection with filter {ftr}")
        return self.__database.get_collection(collection).find(ftr)

    def create_collection(self, collection: str, **kwargs):
        print(f"DatabaseConnection#create_collection -> Creating collection with name {collection}")
        self.__database.create_collection(collection, **kwargs)

    def run_command(self, command: dict):
        caller_name = inspect.stack()[1][3]
        print(f"DatabaseConnection#run_command -> Running command passed by {caller_name}")
        return self.__database.command(command)

    def find_and_update(self, collection: str, condition: dict, data: dict):
        print(f"DatabaseConnection#find_and_update -> Finding and updating collection {collection}")
        return self.__database.get_collection(collection).find_one_and_update(condition, data)

    def ping(self, timeout_seconds: float = 2.0) -> None:
        """Raises a pymongo error when the database does not answer within `timeout_seconds`."""
        with pymongo.timeout(timeout_seconds):
            self.__database.command("ping")
