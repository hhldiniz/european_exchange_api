import xml.etree.ElementTree as ElementTree

import mongomock
import pytest

ECB_XML = """<?xml version="1.0" encoding="UTF-8"?>
<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01"
                 xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
  <Cube>
    <Cube time="2024-12-02">
      <Cube currency="USD" rate="1.2"/>
      <Cube currency="BRL" rate="6.0"/>
    </Cube>
    <Cube time="2024-01-15">
      <Cube currency="USD" rate="1.1"/>
      <Cube currency="BRL" rate="5.5"/>
    </Cube>
  </Cube>
</gesmes:Envelope>"""


class _FakeProvider:
    def __init__(self, database):
        self._database = database

    def get_database(self):
        return self._database


@pytest.fixture(autouse=True)
def isolated_currencies_cache():
    from api.routes import clear_currencies_cache

    clear_currencies_cache()
    yield
    clear_currencies_cache()


@pytest.fixture
def database(monkeypatch):
    from dao.base_dao import BaseDao
    from repository.currency_repository import reset_cache_memo
    from util import db_connection
    from util.singleton import Singleton

    # Process-level caches must not leak between tests that use different databases
    BaseDao._indexes_ready.clear()
    reset_cache_memo()

    db = mongomock.MongoClient().get_database("test")
    create_collection = db.create_collection
    # mongomock does not support collection options such as `validator`
    monkeypatch.setattr(db, "create_collection", lambda name, **_: create_collection(name))
    monkeypatch.setattr(db_connection, "get_provider", lambda: _FakeProvider(db))
    Singleton._instances.pop(db_connection.DatabaseConnection, None)
    yield db
    Singleton._instances.pop(db_connection.DatabaseConnection, None)
    BaseDao._indexes_ready.clear()
    reset_cache_memo()


@pytest.fixture
def ecb_xml():
    return ECB_XML


@pytest.fixture
def repository(database, monkeypatch, ecb_xml):
    from repository.currency_repository import CurrencyRepository

    calls = []

    def fake_request(url):
        calls.append(url)
        return ElementTree.fromstring(ecb_xml)

    monkeypatch.setattr(CurrencyRepository, "_request_remote_data", staticmethod(fake_request))
    repo = CurrencyRepository()
    repo.download_calls = calls
    return repo
