import pymongo
from pymongo import MongoClient

from config import Config
from util.providers.base_database_provider import BaseDatabaseProvider


class RemoteDatabaseProvider(BaseDatabaseProvider):
    def get_connection(self) -> MongoClient:
        """Connects to the MongoDB instance given by the DB_URI environment variable.

        DB_USER and DB_PASSWORD are optional and passed separately, so they never need to be escaped in the URI.
        """
        if not Config.DB_URI.value:
            raise RuntimeError("DB_URI environment variable must be set to connect to a remote database")
        credentials = {}
        if Config.DB_USER.value:
            credentials = {"username": Config.DB_USER.value, "password": Config.DB_PASSWORD.value}
        return pymongo.MongoClient(Config.DB_URI.value, **credentials)
