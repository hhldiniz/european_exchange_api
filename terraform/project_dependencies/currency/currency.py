from typing import Any, Optional

import requests

import constants
from util.response import Response, CommonHeaders, ResponseCodes
from util.sns_event_mapping import get_data_from_sns_event

REQUEST_TIMEOUT_SECONDS = 20


def get_currencies_lambda_handler(event: dict, context: Optional[dict]) -> dict[str, Any]:
    return get_currencies(get_data_from_sns_event(event), context)


def get_currencies(event: Any, context: Optional[dict]) -> dict[str, Any]:
    print("Passed event:", event)
    if context:
        print("Passed context:", context)
    headers = {
        CommonHeaders.ContentType.value: "application/json"
    }
    try:
        currency_list_res = requests.get(url=constants.currencies_url, timeout=REQUEST_TIMEOUT_SECONDS)
        currency_list_res.raise_for_status()
    except requests.RequestException as e:
        return Response(status_code=ResponseCodes.Status500.value[0], headers={},
                        body=f"{type(e).__name__}: {str(e)}").to_dict()
    body = {
        "currencies": currency_list_res.content.decode("utf-8")
    }
    return Response(status_code=ResponseCodes.Status200.value[0], headers=headers, body=body).to_dict()
