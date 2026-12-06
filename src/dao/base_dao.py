import abc
import logging
import threading
from abc import ABC

import pymongo
from pymongo import IndexModel
from pymongo.errors import CollectionInvalid, PyMongoError

from model.base_model import BaseModel
from util.db_connection import DatabaseConnection

logger = logging.getLogger(__name__)


INDEX_CREATION_TIMEOUT_SECONDS = 5.0


class BaseDao(ABC):
    # Collections whose indexes were already ensured by this process
    _indexes_ready: set[str] = set()
    _indexes_lock = threading.Lock()

    def __init__(self):
        self.db_connection = DatabaseConnection()
        self._schema_validated = False
        self._ensure_indexes()

    @abc.abstractmethod
    def insert(self, *model: BaseModel):
        self._validate()

    @abc.abstractmethod
    def delete(self, *model: BaseModel):
        self._validate()

    @abc.abstractmethod
    def update(self, *model: BaseModel):
        self._validate()

    @abc.abstractmethod
    def select_one(self, ftr: dict) -> BaseModel:
        pass

    @abc.abstractmethod
    def select_many(self, ftr: dict) -> [BaseModel]:
        pass

    @property
    @abc.abstractmethod
    def schema(self) -> dict:
        pass

    @property
    @abc.abstractmethod
    def collection(self) -> str:
        pass

    @property
    def indexes(self) -> list[IndexModel]:
        """Indexes the DAO queries rely on. Created once per process, `createIndex` is idempotent."""
        return []

    def _ensure_indexes(self):
        if self.collection in BaseDao._indexes_ready or not self.indexes:
            return
        with BaseDao._indexes_lock:
            if self.collection in BaseDao._indexes_ready:
                return
            try:
                with pymongo.timeout(INDEX_CREATION_TIMEOUT_SECONDS):
                    self.db_connection.create_indexes(self.collection, self.indexes)
            except PyMongoError as e:
                # Queries still work without indexes, only slower: retry on the next DAO instance
                logger.warning("Could not create indexes", extra={"collection": self.collection,
                                                                  "error_type": type(e).__name__, "error": str(e)})
                return
            BaseDao._indexes_ready.add(self.collection)
            logger.info("Indexes ensured", extra={"collection": self.collection,
                                                  "indexes": [index.document["name"] for index in self.indexes]})

    def _build_validator(self) -> dict:
        properties = {}
        required = []
        for field_key, field in self.schema.items():
            field_properties = {}
            if 'type' in field:
                field_properties['bsonType'] = field['type']
            if field.get('required') is True:
                required.append(field_key)
            properties[field_key] = field_properties

        json_schema = {'bsonType': 'object', 'properties': properties}
        if required:
            json_schema['required'] = required
        return {'$jsonSchema': json_schema}

    def _validate(self):
        """Makes sure the collection exists with the DAO schema as its validator.

        The validator is attached when the collection is created, because `collMod` needs the `dbAdmin` role while
        `createCollection` is granted by `readWrite`, which is the role the API database user has.
        """
        if self._schema_validated:
            return
        logger.debug("Ensuring collection schema", extra={"collection": self.collection})
        try:
            self.db_connection.create_collection(self.collection, validator=self._build_validator())
        except CollectionInvalid as e:
            logger.debug("Collection already exists", extra={"collection": self.collection, "detail": str(e)})
        self._schema_validated = True
