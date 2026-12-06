import json
from typing import Optional, Any, List

from handlers.action import Action
from repository.currency_repository import CurrencyRepository, EURO_CURRENCY_CODE
from util.json_encoder import MyJsonEncoder
from util.response import CommonHeaders, ResponseCodes, Response
from util.sns_event_mapping import get_data_from_sns_event


def _parse_event(event: Any) -> dict:
    """Returns the request parameters, either from an SNS notification (JSON message) or from a direct invocation."""
    data = get_data_from_sns_event(event)
    if isinstance(data, str):
        data = json.loads(data)
    if not isinstance(data, dict):
        raise ValueError(f"Unsupported event payload: {data}")
    return data


def _parse_symbols(symbols: Any) -> Optional[List[str]]:
    if not symbols:
        return None
    if isinstance(symbols, str):
        symbols = symbols.split(',')
    return [symbol.strip().upper() for symbol in symbols if symbol and symbol.strip()] or None


def get_history_lambda_handler(event: dict, _: Optional[dict]) -> dict[str, Any]:
    params = event
    try:
        print(f"Event: {event}")
        params = _parse_event(event)
        print(f"Params: {params}")
        action: str = params["action"].upper()
        headers = {CommonHeaders.ContentType.value: "application/json"}
        ok_response_code = ResponseCodes.Status200.value[0]
        base = params.get('base') or EURO_CURRENCY_CODE
        symbols = _parse_symbols(params.get('symbols'))
        if action == Action.HISTORY.name:
            body = get_currency_history(base=base, start_at=params['start_at'], end_at=params['end_at'],
                                        symbols=symbols)
            return Response(status_code=ok_response_code, headers=headers, body=body).to_dict()
        elif action == Action.LATEST.name:
            body = get_currency_latest(base=base, symbols=symbols)
            return Response(status_code=ok_response_code, headers=headers, body=body).to_dict()
        else:
            return Response(status_code=ResponseCodes.Status400.value[0], headers={}, body="BAD REQUEST").to_dict()
    except ValueError as e:
        return Response(status_code=ResponseCodes.Status400.value[0], headers={},
                        body=f"{type(e).__name__}: {str(e)}").to_dict()
    except KeyError as e:
        available_keys = list(params.keys()) if isinstance(params, dict) else []
        return Response(status_code=ResponseCodes.Status400.value[0], headers={},
                        body=f"{e}: Could not read key from dict. Available keys in event are {available_keys}"
                        ).to_dict()
    except Exception as e:
        return Response(status_code=ResponseCodes.Status500.value[0], headers={},
                        body=f"{type(e).__name__}: {str(e)}.\n Passed attributes: {params}").to_dict()


def get_currency_history(base: str, start_at: Optional[str], end_at: Optional[str],
                         symbols: Optional[List[str]]) -> str:
    print("Request /history")
    currency_repository = CurrencyRepository()
    return json.dumps(currency_repository.get_all(base, start_at, end_at, symbols), cls=MyJsonEncoder)


def get_currency_latest(base: str, symbols: Optional[List[str]]) -> str:
    print("Request /latest")
    currency_repository = CurrencyRepository()
    return json.dumps(currency_repository.get_latest(base, symbols), cls=MyJsonEncoder)
