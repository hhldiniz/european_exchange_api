import os
import sys

import mongomock
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPENDENCIES = os.path.join(ROOT, "terraform", "project_dependencies")

# Mirror the Lambda runtime: the common layer is mounted on /opt/python and each function zip is the task root
for path in (os.path.join(DEPENDENCIES, "common", "python"),
             os.path.join(DEPENDENCIES, "history"),
             os.path.join(DEPENDENCIES, "currency")):
    if path not in sys.path:
        sys.path.insert(0, path)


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
