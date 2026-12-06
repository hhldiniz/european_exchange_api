from pydantic import BaseModel


class CurrencyRate(BaseModel):
    currency_code: str
    rate: float
    historical_date: str
    timestamp: float
    friendly_name: str
