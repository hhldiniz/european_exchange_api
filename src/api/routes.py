import datetime
from typing import Annotated, Optional

import requests
from fastapi import APIRouter, Depends, HTTPException, Query, Response

import constants
from api.schemas import CurrencyRate
from repository.currency_repository import CurrencyRepository, DATE_FORMAT, EURO_CURRENCY_CODE

REQUEST_TIMEOUT_SECONDS = 20

router = APIRouter()

BaseQuery = Annotated[str, Query(pattern="^[A-Za-z]{3}$", description="Base currency code, e.g. EUR")]
SymbolsQuery = Annotated[Optional[str], Query(description="Comma separated currency codes, e.g. USD,BRL")]


def get_currency_repository() -> CurrencyRepository:
    return CurrencyRepository()


def parse_symbols(symbols: Optional[str]) -> Optional[list[str]]:
    if not symbols:
        return None
    return [symbol.strip().upper() for symbol in symbols.split(",") if symbol.strip()] or None


@router.get("/latest", response_model=list[CurrencyRate], summary="Rates of the latest available date")
def get_latest(repository: Annotated[CurrencyRepository, Depends(get_currency_repository)],
               base: BaseQuery = EURO_CURRENCY_CODE,
               symbols: SymbolsQuery = None) -> list[CurrencyRate]:
    return [CurrencyRate.from_model(currency) for currency in repository.get_latest(base, parse_symbols(symbols))]


@router.get("/history", response_model=list[CurrencyRate], summary="Historical rates in a date range")
def get_history(repository: Annotated[CurrencyRepository, Depends(get_currency_repository)],
                start_at: Annotated[datetime.date, Query(description="First date (YYYY-MM-DD)")],
                end_at: Annotated[datetime.date, Query(description="Last date (YYYY-MM-DD)")],
                base: BaseQuery = EURO_CURRENCY_CODE,
                symbols: SymbolsQuery = None) -> list[CurrencyRate]:
    if start_at > end_at:
        raise HTTPException(status_code=400, detail="start_at must be before or equal to end_at")
    currencies = repository.get_all(base, start_at.strftime(DATE_FORMAT), end_at.strftime(DATE_FORMAT),
                                    parse_symbols(symbols))
    return [CurrencyRate.from_model(currency) for currency in currencies]


@router.get("/currencies", summary="List of currencies (XML)", response_class=Response,
            responses={200: {"content": {"application/xml": {}}}})
def get_currencies() -> Response:
    try:
        upstream = requests.get(url=constants.currencies_url, timeout=REQUEST_TIMEOUT_SECONDS)
        upstream.raise_for_status()
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Could not fetch the currency list: {type(e).__name__}")
    return Response(content=upstream.content, media_type="application/xml")
