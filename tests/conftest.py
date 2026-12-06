import mongomock
import pytest


class _FakeProvider:
    def __init__(self, database):
        self._database = database

    def get_database(self):
        return self._database


@pytest.fixture
def database(monkeypatch):
    from util import db_connection
    from util.singleton import Singleton

    db = mongomock.MongoClient().get_database("test")
    create_collection = db.create_collection
    # mongomock does not support collection options such as `validator`
    monkeypatch.setattr(db, "create_collection", lambda name, **_: create_collection(name))
    monkeypatch.setattr(db_connection, "get_provider", lambda: _FakeProvider(db))
    Singleton._instances.pop(db_connection.DatabaseConnection, None)
    yield db
    Singleton._instances.pop(db_connection.DatabaseConnection, None)
