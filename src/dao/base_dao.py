import abc
import logging
from abc import ABC

from pymongo.errors import CollectionInvalid

from model.base_model import BaseModel
from util.db_connection import DatabaseConnection

logger = logging.getLogger(__name__)


class BaseDao(ABC):
    def __init__(self):
        self.db_connection = DatabaseConnection()
        self._schema_validated = False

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
