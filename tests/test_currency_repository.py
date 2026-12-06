import datetime
import xml.etree.ElementTree as ElementTree

import pytest

from model.cache import Cache
from model.currency import Currency
from repository.cache_repository import CacheRepository
from repository.currency_repository import CurrencyRepository


def _rates(currencies):
    return {(c.currency_code, c.historical_date): round(c.rate, 6) for c in currencies}


def test_parse_xml_content(ecb_xml):
    currencies = CurrencyRepository._parse_xml_content(ElementTree.fromstring(ecb_xml))
    assert _rates(currencies) == {("USD", "2024-12-02"): 1.2, ("BRL", "2024-12-02"): 6.0,
                                  ("USD", "2024-01-15"): 1.1, ("BRL", "2024-01-15"): 5.5}


def test_normalize_by_base_uses_rate_of_same_date_and_does_not_mutate_input():
    data = [Currency("USD", 1.1, "2024-01-15"), Currency("BRL", 5.5, "2024-01-15"),
            Currency("USD", 1.2, "2024-12-02"), Currency("BRL", 6.0, "2024-12-02")]

    result = CurrencyRepository.normalize_by_base("usd", data)

    assert _rates(result) == {
        ("USD", "2024-01-15"): 1.0, ("BRL", "2024-01-15"): 5.0, ("EUR", "2024-01-15"): round(1 / 1.1, 6),
        ("USD", "2024-12-02"): 1.0, ("BRL", "2024-12-02"): 5.0, ("EUR", "2024-12-02"): round(1 / 1.2, 6),
    }
    assert [c.rate for c in data] == [1.1, 5.5, 1.2, 6.0]


def test_normalize_by_euro_keeps_rates():
    result = CurrencyRepository.normalize_by_base("EUR", [Currency("USD", 1.1, "2024-01-15")])
    assert _rates(result) == {("USD", "2024-01-15"): 1.1, ("EUR", "2024-01-15"): 1.0}


def test_normalize_by_unknown_base_raises_value_error():
    with pytest.raises(ValueError):
        CurrencyRepository.normalize_by_base("XYZ", [Currency("USD", 1.1, "2024-01-15")])


def test_filter_local_list_compares_months():
    data = [Currency("USD", 1.1, "2024-01-15"), Currency("USD", 1.2, "2024-12-02"),
            Currency("BRL", 6.0, "2024-12-02")]

    result = CurrencyRepository.filter_local_list(data, "2024-12-01", "2024-12-31", ["usd"])

    assert _rates(result) == {("USD", "2024-12-02"): 1.2}


def test_filter_local_list_rejects_invalid_dates():
    with pytest.raises(ValueError):
        CurrencyRepository.filter_local_list([], "2024/12/01", None, None)


def test_cache_default_timestamp_is_computed_per_instance():
    first = Cache()
    assert Cache(timestamp=0).timestamp == 0
    assert Cache().timestamp >= first.timestamp
    assert abs(first.timestamp - datetime.datetime.now().timestamp()) < 5


def test_cache_expiration():
    now = datetime.datetime(2024, 12, 2, 12, 0)
    fresh = Cache(timestamp=(now - datetime.timedelta(minutes=30)).timestamp())
    stale = Cache(timestamp=(now - datetime.timedelta(hours=2)).timestamp())
    day_old = Cache(timestamp=(now - datetime.timedelta(days=1, minutes=30)).timestamp())

    assert not CacheRepository.is_expired(fresh, now)
    assert CacheRepository.is_expired(stale, now)
    assert CacheRepository.is_expired(day_old, now)


def test_empty_database_triggers_download(repository, database):
    result = repository.get_all("EUR", "2024-01-01", "2024-01-31", ["USD"])

    assert _rates(result) == {("USD", "2024-01-15"): 1.1}
    assert len(repository.download_calls) == 1
    assert database.currency.count_documents({}) == 4
    assert database.cache.count_documents({"is_valid": True}) == 1


def test_valid_cache_reads_from_database(repository, database):
    repository.get_all("EUR", "2024-01-01", "2024-12-31", None)

    result = repository.get_all("BRL", "2024-12-01", "2024-12-31", ["usd", "EUR"])

    assert len(repository.download_calls) == 1
    assert _rates(result) == {("USD", "2024-12-02"): 0.2, ("EUR", "2024-12-02"): round(1 / 6.0, 6)}


def test_refresh_does_not_duplicate_stored_history(repository, database):
    from repository.currency_repository import reset_cache_memo

    repository.get_all("EUR", None, None, None)
    database.cache.update_many({}, {"$set": {"is_valid": False}})
    reset_cache_memo()

    repository.get_all("EUR", None, None, None)

    assert len(repository.download_calls) == 2
    assert database.currency.count_documents({}) == 4


def test_get_latest(repository, database):
    assert _rates(repository.get_latest("USD", ["BRL"])) == {("BRL", "2024-12-02"): 5.0}
    # Second call is served by the database
    assert _rates(repository.get_latest("EUR", None)) == {("USD", "2024-12-02"): 1.2, ("BRL", "2024-12-02"): 6.0,
                                                          ("EUR", "2024-12-02"): 1.0}
    assert len(repository.download_calls) == 1


def test_concurrent_requests_refresh_only_once(repository, database):
    import threading

    barrier = threading.Barrier(4)
    errors = []

    def call():
        try:
            barrier.wait()
            repository.get_latest("EUR", None)
        except Exception as e:  # pragma: no cover - surfaced by the assertion below
            errors.append(e)

    threads = [threading.Thread(target=call) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(repository.download_calls) == 1
    assert database.currency.count_documents({}) == 4


def test_valid_cache_is_remembered_in_process(repository, database):
    repository.get_latest("EUR", None)
    # With the cache known to be valid in this process, the cache collection is not read again
    database.cache.delete_many({})

    repository.get_latest("EUR", None)

    assert len(repository.download_calls) == 1


def test_first_refresh_downloads_full_history(repository):
    import constants

    repository.get_latest("EUR", None)

    assert repository.download_calls == [constants.history_all_time_url]


def test_refresh_uses_90_days_file_when_database_is_recent(repository, database):
    import constants
    from repository.currency_repository import reset_cache_memo

    recent = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    database.currency.insert_one({"currency_code": "USD", "rate": 1.1, "historical_date": recent,
                                  "timestamp": 0.0, "friendly_name": "USD"})
    reset_cache_memo()

    repository.get_latest("EUR", None)

    assert repository.download_calls == [constants.history_90_days_url]


def test_indexes_are_created(repository, database):
    repository.get_latest("EUR", None)

    assert "historical_date_currency_code" in database.currency.index_information()
    assert "is_valid_timestamp" in database.cache.index_information()
