import pytest

from util.providers import database_provider
from util.providers.local_database_provider import LocalDatabaseProvider
from util.providers.remote_database_provider import RemoteDatabaseProvider


class _FakeConfigValue:
    def __init__(self, value):
        self.value = value


def test_production_uses_remote_provider(monkeypatch):
    monkeypatch.setattr(database_provider, "Config", type("C", (), {"SERVER_ENV": _FakeConfigValue("PROD")}))
    assert isinstance(database_provider.get_provider(), RemoteDatabaseProvider)


def test_other_environments_use_local_provider(monkeypatch):
    monkeypatch.setattr(database_provider, "Config", type("C", (), {"SERVER_ENV": _FakeConfigValue("TEST")}))
    assert isinstance(database_provider.get_provider(), LocalDatabaseProvider)


def test_remote_provider_requires_db_uri(monkeypatch):
    from util.providers import remote_database_provider
    monkeypatch.setattr(remote_database_provider, "Config",
                        type("C", (), {"DB_URI": _FakeConfigValue(None), "DB_USER": _FakeConfigValue(None),
                                       "DB_PASSWORD": _FakeConfigValue(None)}))
    with pytest.raises(RuntimeError):
        RemoteDatabaseProvider().get_connection()


def test_remote_provider_uses_db_uri_and_credentials(monkeypatch):
    from util.providers import remote_database_provider
    received = {}
    monkeypatch.setattr(remote_database_provider, "Config",
                        type("C", (), {"DB_URI": _FakeConfigValue("mongodb://db.example:27017"),
                                       "DB_USER": _FakeConfigValue("user"),
                                       "DB_PASSWORD": _FakeConfigValue("p@ss:/word")}))
    monkeypatch.setattr(remote_database_provider.pymongo, "MongoClient",
                        lambda uri, **kwargs: received.update(uri=uri, **kwargs) or "client")

    assert RemoteDatabaseProvider().get_connection() == "client"
    assert received == {"uri": "mongodb://db.example:27017", "username": "user", "password": "p@ss:/word"}
