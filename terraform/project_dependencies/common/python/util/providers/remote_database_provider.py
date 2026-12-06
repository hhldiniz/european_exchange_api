from urllib.parse import quote_plus

import pymongo
from pymongo import MongoClient

from config import Config
from util.providers.base_database_provider import BaseDatabaseProvider


class RemoteDatabaseProvider(BaseDatabaseProvider):
    def get_connection(self) -> MongoClient:
        # Credentials must be percent-escaped, otherwise characters like '@', ':' or '/' break the connection URI
        user = quote_plus(Config.DB_USER.value or "")
        password = quote_plus(Config.DB_PASSWORD.value or "")
        connection = pymongo.MongoClient(
            f"mongodb+srv://{user}:{password}@exhange-api-cluster.9wao9.mongodb.net/"
            f"?retryWrites=true&w=majority&appName=exhange-api-cluster")
        return connection
