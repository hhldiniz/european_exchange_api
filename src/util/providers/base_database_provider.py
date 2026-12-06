import abc
import logging

from pymongo import MongoClient

from config import Config

logger = logging.getLogger(__name__)


class BaseDatabaseProvider(abc.ABC):

    @abc.abstractmethod
    def get_connection(self) -> MongoClient:
        pass

    def get_database(self):
        logger.info("Connecting to database", extra={"database": Config.DB_NAME.value, "provider": type(self).__name__})
        return self.get_connection().get_database(Config.DB_NAME.value)
