import datetime
import logging
import threading
import time
import xml.etree.ElementTree as ElementTree
from typing import Optional

from requests import get

import constants
from dao.currency_dao import CurrencyDao
from model.currency import Currency
from model.cache import Cache
from repository.cache_repository import CACHE_TTL, CacheRepository

logger = logging.getLogger(__name__)

EURO_CURRENCY_CODE = "EUR"
DATE_FORMAT = "%Y-%m-%d"
REQUEST_TIMEOUT_SECONDS = 20

# The 90 days file covers about 64 business days; use it while the stored history is newer than this
INCREMENTAL_REFRESH_MAX_AGE = datetime.timedelta(days=60)

# Serializes refreshes so concurrent requests on an expired cache download and store the data only once
_refresh_lock = threading.Lock()
# Epoch time until which this process knows the cache is valid, so valid-cache checks skip the database
_cache_valid_until = 0.0


def _remember_valid_cache(cache: Cache) -> None:
    global _cache_valid_until
    _cache_valid_until = cache.timestamp + CACHE_TTL.total_seconds()


def reset_cache_memo() -> None:
    """Forgets the in-process cache validity, so the next request checks the database again."""
    global _cache_valid_until
    _cache_valid_until = 0.0


class CurrencyRepository:
    def __init__(self):
        self._currency_dao = CurrencyDao()
        self._cache_repository = CacheRepository()

    @staticmethod
    def _request_remote_data(url: str) -> ElementTree.Element:
        logger.info("Downloading ECB rates", extra={"url": url})
        res = get(url, timeout=REQUEST_TIMEOUT_SECONDS)
        res.raise_for_status()
        logger.info("ECB rates downloaded", extra={"status_code": res.status_code, "bytes": len(res.content)})
        return ElementTree.fromstring(res.content)

    @staticmethod
    def _parse_xml_content(content: ElementTree.Element) -> [Currency]:
        currency_list = []
        timestamp = datetime.datetime.now().timestamp()
        for item in content.iter():
            time = item.get("time")
            if time is None:
                continue
            for currency_xml_obj in item:
                currency_code = currency_xml_obj.get("currency")
                rate = currency_xml_obj.get("rate")
                if currency_code is None or rate is None:
                    continue
                currency_list.append(Currency(currency_code=currency_code, rate=float(rate), historical_date=time,
                                              timestamp=timestamp, friendly_name=currency_code))
        logger.debug("ECB XML parsed", extra={"records": len(currency_list)})
        return currency_list

    @staticmethod
    def parse_date(value: Optional[str], name: str) -> Optional[datetime.date]:
        if not value:
            return None
        try:
            return datetime.datetime.strptime(value, DATE_FORMAT).date()
        except ValueError:
            raise ValueError(f"Invalid {name} '{value}'. Expected format: YYYY-MM-DD")

    @staticmethod
    def filter_local_list(currency_data: [Currency], start_at: Optional[str], end_at: Optional[str],
                          symbols: Optional[list[str]]) -> [Currency]:
        # Dates are validated once and then compared as ISO strings (YYYY-MM-DD sorts lexicographically), instead of
        # parsing the date of every record
        start_date = CurrencyRepository.parse_date(start_at, "start_at")
        end_date = CurrencyRepository.parse_date(end_at, "end_at")
        start_iso = start_date.isoformat() if start_date else None
        end_iso = end_date.isoformat() if end_date else None
        symbol_set = {symbol.upper() for symbol in symbols} if symbols else None

        def check_currency(currency: Currency) -> bool:
            if symbol_set is not None and currency.currency_code not in symbol_set:
                return False
            if start_iso is not None and currency.historical_date < start_iso:
                return False
            if end_iso is not None and currency.historical_date > end_iso:
                return False
            return True

        result = [currency for currency in currency_data if check_currency(currency)]
        logger.debug("Rates filtered", extra={"start_at": start_at, "end_at": end_at, "symbols": symbols,
                                              "input_records": len(currency_data), "records": len(result)})
        return result

    @staticmethod
    def normalize_by_base(base_currency_code: str, currency_data: [Currency]) -> [Currency]:
        """Converts EUR based rates into rates based on `base_currency_code`, date by date.

        The ECB publishes rates against the euro, so the euro itself is not part of the data set and is added with
        rate 1 for each date. Input objects are never mutated. Duplicated (currency, date) records are collapsed.
        """
        base_currency_code = base_currency_code.upper()

        by_date: dict[str, dict[str, Currency]] = {}
        for currency in currency_data:
            by_date.setdefault(currency.historical_date, {})[currency.currency_code] = currency

        if by_date and not any(base_currency_code == EURO_CURRENCY_CODE or base_currency_code in currencies
                               for currencies in by_date.values()):
            raise ValueError(f"Unknown base currency '{base_currency_code}'")

        result = []
        for historical_date, currencies in by_date.items():
            any_currency = next(iter(currencies.values()))
            rates = {code: currency.rate for code, currency in currencies.items()}
            rates[EURO_CURRENCY_CODE] = 1.0
            base_rate = rates.get(base_currency_code)
            if not base_rate:
                logger.debug("Base currency missing on date, skipping it",
                             extra={"base": base_currency_code, "historical_date": historical_date})
                continue
            for code, rate in rates.items():
                source = currencies.get(code)
                result.append(Currency(currency_code=code,
                                       rate=rate / base_rate,
                                       historical_date=historical_date,
                                       timestamp=source.timestamp if source else any_currency.timestamp,
                                       friendly_name=source.friendly_name if source else code))
        logger.debug("Rates normalized", extra={"base": base_currency_code, "input_records": len(currency_data),
                                                "records": len(result)})
        return result

    def _ensure_fresh_data(self) -> None:
        """Refreshes the stored rates from the ECB when the cache expired. Afterwards the database is up to date."""
        if time.time() < _cache_valid_until:
            return
        cache = self._cache_repository.get_valid_cache()
        if cache.is_valid:
            logger.debug("Cache is valid")
            _remember_valid_cache(cache)
            return

        with _refresh_lock:
            # Another request may have refreshed the data while this one waited for the lock
            if time.time() < _cache_valid_until:
                return
            cache = self._cache_repository.get_valid_cache()
            if cache.is_valid:
                logger.info("Cache was refreshed by another request")
                _remember_valid_cache(cache)
                return
            _remember_valid_cache(self._refresh())

    def _refresh(self) -> Cache:
        logger.info("Cache expired or missing, refreshing rates")
        latest_stored_date = self._currency_dao.select_latest_historical_date()
        recent_threshold = (datetime.date.today() - INCREMENTAL_REFRESH_MAX_AGE).isoformat()
        # The full history is ~8 MB and ~200k records; once the database is up to date the 90 days file is enough
        incremental = latest_stored_date is not None and latest_stored_date >= recent_threshold
        url = constants.history_90_days_url if incremental else constants.history_all_time_url
        currency_data = self._parse_xml_content(self._request_remote_data(url))
        # Only store dates that are not in the database yet, otherwise each refresh would duplicate the history
        new_currency_data = [currency for currency in currency_data
                             if latest_stored_date is None or currency.historical_date > latest_stored_date]
        self._currency_dao.insert(*new_currency_data)
        cache = self._cache_repository.update_cache()
        logger.info("Rates refreshed", extra={"source": "90_days" if incremental else "full_history",
                                              "downloaded_records": len(currency_data),
                                              "stored_records": len(new_currency_data),
                                              "latest_stored_date": latest_stored_date})
        return cache

    def _normalize_and_filter(self, base_currency_code: str, currency_data: [Currency],
                              symbols: Optional[list[str]]) -> [Currency]:
        return self.filter_local_list(self.normalize_by_base(base_currency_code, currency_data), None, None, symbols)

    @staticmethod
    def _symbols_db_filter(base_currency_code: str, symbols: Optional[list[str]]) -> dict:
        if not symbols:
            return {}
        # The base currency is always needed to normalize the rates
        return {'currency_code': {'$in': sorted({*symbols, base_currency_code})}}

    def get_all(self, base_currency_code: str, start_at: Optional[str], end_at: Optional[str],
                symbols: Optional[list[str]]) -> [Currency]:
        base_currency_code = base_currency_code.upper()
        symbols = [symbol.upper() for symbol in symbols] if symbols else None
        # Fail fast on malformed dates
        self.parse_date(start_at, "start_at")
        self.parse_date(end_at, "end_at")
        logger.debug("Getting historical rates", extra={"base": base_currency_code, "start_at": start_at,
                                                        "end_at": end_at, "symbols": symbols})

        self._ensure_fresh_data()
        filters = self._symbols_db_filter(base_currency_code, symbols)
        date_filter = {}
        if start_at:
            date_filter['$gte'] = start_at
        if end_at:
            date_filter['$lte'] = end_at
        if date_filter:
            filters['historical_date'] = date_filter
        currency_data = self._currency_dao.select_many(filters)
        return self._normalize_and_filter(base_currency_code, currency_data, symbols)

    def get_latest(self, base_currency_code: str, symbols: Optional[list[str]]) -> [Currency]:
        base_currency_code = base_currency_code.upper()
        symbols = [symbol.upper() for symbol in symbols] if symbols else None
        logger.debug("Getting latest rates", extra={"base": base_currency_code, "symbols": symbols})

        self._ensure_fresh_data()
        latest_date = self._currency_dao.select_latest_historical_date()
        if latest_date is None:
            return []
        filters = self._symbols_db_filter(base_currency_code, symbols)
        filters['historical_date'] = latest_date
        currency_data = self._currency_dao.select_many(filters)
        return self._normalize_and_filter(base_currency_code, currency_data, symbols)

    def insert(self, *currency):
        logger.debug("Inserting currencies", extra={"count": len(currency)})
        self._currency_dao.insert(*currency)

    def delete(self, *currency):
        logger.debug("Deleting currencies", extra={"count": len(currency)})
        self._currency_dao.delete(*currency)

    def select_one(self, ftr: dict) -> Optional[Currency]:
        logger.debug("Selecting one currency", extra={"filter": ftr})
        return self._currency_dao.select_one(ftr)
