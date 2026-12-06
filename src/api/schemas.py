from pydantic import BaseModel

from model.currency import Currency


class CurrencyRate(BaseModel):
    currency_code: str
    rate: float
    historical_date: str
    timestamp: float
    friendly_name: str

    @classmethod
    def from_model(cls, currency: Currency) -> "CurrencyRate":
        return cls(**currency.to_dict())
