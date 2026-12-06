import logging
from typing import Optional

import pymongo
from pymongo import IndexModel
from pymongo.results import InsertManyResult, DeleteResult, UpdateResult, InsertOneResult

from dao.base_dao import BaseDao
from model.currency import Currency

logger = logging.getLogger(__name__)


class CurrencyDao(BaseDao):
    def __init__(self):
        super().__init__()

    def insert(self, *currency: Currency) -> [InsertOneResult, InsertManyResult, None]:
        super().insert(*currency)
        if len(currency) == 1:
            return self.db_connection.insert(self.collection, currency[0].to_dict())
        elif len(currency) > 1:
            return self.db_connection.insert_many(self.collection,
                                                  [this_currency.to_dict() for this_currency in currency])
        else:
            logger.debug("Nothing to insert", extra={"collection": self.collection})
            return None

    def delete(self, *currency: Currency) -> [DeleteResult, None]:
        super().delete(*currency)
        if len(currency) == 1:
            return self.db_connection.delete_one(self.collection, {'currency_code': currency[0].currency_code,
                                                                   'historical_date': currency[0].historical_date})
        elif len(currency) > 1:
            return self.db_connection.delete_many(self.collection, {'$or': [
                {'currency_code': this_currency.currency_code, 'historical_date': this_currency.historical_date}
                for this_currency in currency]})
        else:
            logger.debug("Nothing to delete", extra={"collection": self.collection})
            return None

    def update(self, *currency: Currency) -> [UpdateResult]:
        super().update(*currency)
        if not currency:
            logger.debug("Nothing to update", extra={"collection": self.collection})
        return [self.db_connection.update_one(self.collection,
                                              {'currency_code': this_currency.currency_code,
                                               'historical_date': this_currency.historical_date},
                                              this_currency.to_dict())
                for this_currency in currency]

    # `_id` is never used and decoding ObjectIds is a measurable part of reading large ranges
    _PROJECTION = {'_id': 0}

    def select_one(self, ftr: dict, sort_by: [list[tuple], tuple, str, None] = None) -> Optional[Currency]:
        data = self.db_connection.select_one(self.collection, ftr, sort_by, projection=self._PROJECTION)
        return Currency().from_dict(data) if data is not None else None

    def select_latest_historical_date(self) -> Optional[str]:
        # Served by the (historical_date, currency_code) index: reads a single index entry
        data = self.db_connection.select_one(self.collection, {}, ('historical_date', pymongo.DESCENDING),
                                             projection={'_id': 0, 'historical_date': 1})
        return data["historical_date"] if data is not None else None

    def select_many(self, ftr: dict) -> [Currency]:
        return [Currency().from_dict(obj)
                for obj in self.db_connection.select_many(self.collection, ftr, projection=self._PROJECTION)]

    @property
    def indexes(self) -> list[IndexModel]:
        return [IndexModel([('historical_date', pymongo.DESCENDING), ('currency_code', pymongo.ASCENDING)],
                           name='historical_date_currency_code')]

    @property
    def schema(self) -> dict:
        return {
            'currency_code': {
                'type': 'string',
                'length': 3,
                'required': True,
                'coerce': str.upper,
                'nullable': False
            },
            'rate': {
                'type': 'double',
                'required': True,
                'nullable': False,
            },
            'historical_date': {
                'type': 'string',
                'required': True,
                'nullable': False
            },
            'timestamp': {
                'type': 'double',
                'required': True,
                'nullable': False
            },
            'friendly_name': {
                'type': 'string',
                'required': False,
                'nullable': True
            }
        }

    @property
    def collection(self) -> str:
        return "currency"
