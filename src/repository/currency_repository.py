import datetime
import threading
import xml.etree.ElementTree as ElementTree
from typing import Optional

from requests import get

import constants
from dao.currency_dao import CurrencyDao
from model.currency import Currency
from repository.cache_repository import CacheRepository

EURO_CURRENCY_CODE = "EUR"
DATE_FORMAT = "%Y-%m-%d"
REQUEST_TIMEOUT_SECONDS = 20

# Serializes refreshes so concurrent requests on an expired cache download and store the data only once
_refresh_lock = threading.Lock()


class CurrencyRepository:
    def __init__(self):
        self._currency_dao = CurrencyDao()
        self._cache_repository = CacheRepository()

    @staticmethod
    def _request_remote_data() -> ElementTree.Element:
        print("CurrencyRepository#_request_remote_data -> Requesting remote data")
        res = get(constants.history_all_time_url, timeout=REQUEST_TIMEOUT_SECONDS)
        res.raise_for_status()
        print("CurrencyRepository#_request_remote_data -> Remote data requested")
        return ElementTree.fromstring(res.content)

    @staticmethod
    def _parse_xml_content(content: ElementTree.Element) -> [Currency]:
        print("CurrencyRepository#_parse_xml_content -> Beginning xml parsing")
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
        print(f"CurrencyRepository#_parse_xml_content -> Xml parsing completed ({len(currency_list)} records)")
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
        print(f"CurrencyRepository#filter_local_list -> Applying local data filter with params: "
              f"start_at = {start_at}, end_at = {end_at}, symbols = {symbols}")
        start_date = CurrencyRepository.parse_date(start_at, "start_at")
        end_date = CurrencyRepository.parse_date(end_at, "end_at")
        symbol_set = {symbol.upper() for symbol in symbols} if symbols else None

        def check_currency(currency: Currency) -> bool:
            if symbol_set is not None and currency.currency_code not in symbol_set:
                return False
            if start_date is None and end_date is None:
                return True
            historical_date = datetime.datetime.strptime(currency.historical_date, DATE_FORMAT).date()
            if start_date is not None and historical_date < start_date:
                return False
            if end_date is not None and historical_date > end_date:
                return False
            return True

        result = [currency for currency in currency_data if check_currency(currency)]
        print(f"CurrencyRepository#filter_local_list -> Local data filter complete ({len(result)} records)")
        return result

    @staticmethod
    def normalize_by_base(base_currency_code: str, currency_data: [Currency]) -> [Currency]:
        """Converts EUR based rates into rates based on `base_currency_code`, date by date.

        The ECB publishes rates against the euro, so the euro itself is not part of the data set and is added with
        rate 1 for each date. Input objects are never mutated. Duplicated (currency, date) records are collapsed.
        """
        base_currency_code = base_currency_code.upper()
        print(f"CurrencyRepository#normalize_by_base -> Normalizing {len(currency_data)} records "
              f"with base_currency_code = {base_currency_code}")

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
                print(f"CurrencyRepository#normalize_by_base -> No '{base_currency_code}' rate on {historical_date}")
                continue
            for code, rate in rates.items():
                source = currencies.get(code)
                result.append(Currency(currency_code=code,
                                       rate=rate / base_rate,
                                       historical_date=historical_date,
                                       timestamp=source.timestamp if source else any_currency.timestamp,
                                       friendly_name=source.friendly_name if source else code))
        print("CurrencyRepository#normalize_by_base -> Currency data normalized")
        return result

    def _verify_and_update_cache(self) -> tuple[bool, Optional[list[Currency]]]:
        print("CurrencyRepository#_verify_and_update_cache -> Checking cache data")
        if self._cache_repository.get_valid_cache().is_valid:
            print("CurrencyRepository#_verify_and_update_cache -> Cache is valid")
            return False, None

        with _refresh_lock:
            # Another request may have refreshed the data while this one waited for the lock
            if self._cache_repository.get_valid_cache().is_valid:
                print("CurrencyRepository#_verify_and_update_cache -> Cache refreshed by another request")
                return False, None
            return self._refresh()

    def _refresh(self) -> tuple[bool, list[Currency]]:
        print("CurrencyRepository#_refresh -> Cache is invalid, refreshing data")
        currency_data = self._parse_xml_content(self._request_remote_data())
        # Only store dates that are not in the database yet, otherwise each refresh would duplicate the whole history
        latest_stored_date = self._currency_dao.select_latest_historical_date()
        new_currency_data = [currency for currency in currency_data
                             if latest_stored_date is None or currency.historical_date > latest_stored_date]
        self._currency_dao.insert(*new_currency_data)
        self._cache_repository.update_cache()
        return True, currency_data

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
        print(f"CurrencyRepository#get_all -> base_currency_code = {base_currency_code}, "
              f"start_at = {start_at}, end_at = {end_at}, symbols = {symbols}")

        refreshed, currency_data = self._verify_and_update_cache()
        if refreshed:
            print("CurrencyRepository#get_all -> Using freshly downloaded data")
            currency_data = self.filter_local_list(currency_data, start_at, end_at, None)
        else:
            print("CurrencyRepository#get_all -> Retrieving data from the database")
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
        print(f"CurrencyRepository#get_latest -> base_currency_code = {base_currency_code}, symbols = {symbols}")

        refreshed, currency_data = self._verify_and_update_cache()
        if refreshed:
            if not currency_data:
                return []
            latest_date = max(currency.historical_date for currency in currency_data)
            currency_data = [currency for currency in currency_data if currency.historical_date == latest_date]
        else:
            latest_date = self._currency_dao.select_latest_historical_date()
            if latest_date is None:
                return []
            filters = self._symbols_db_filter(base_currency_code, symbols)
            filters['historical_date'] = latest_date
            currency_data = self._currency_dao.select_many(filters)
        return self._normalize_and_filter(base_currency_code, currency_data, symbols)

    def insert(self, *currency):
        print(f"CurrencyRepository#insert -> Inserting {len(currency)} objects")
        self._currency_dao.insert(*currency)

    def delete(self, *currency):
        print(f"CurrencyRepository#delete -> Deleting {len(currency)} objects")
        self._currency_dao.delete(*currency)

    def select_one(self, ftr: dict) -> Optional[Currency]:
        print(f"CurrencyRepository#select_one -> Retrieving one object with filter {ftr}")
        return self._currency_dao.select_one(ftr)
