import json
import logging
import requests

logger = logging.getLogger("bkash")

BKASH_SANDBOX_BASE_URL = "https://tokenized.sandbox.bka.sh/v1.2.0-beta"
BKASH_LIVE_BASE_URL = "https://tokenized.pay.bka.sh/v1.2.0-beta"


class BkashAPIError(Exception):
    """Raised when bKash returns an application-level error or invalid response."""


def _parse_bkash_response(response, context_label):
    try:
        return json.loads(response.text, strict=False)
    except json.JSONDecodeError as exc:
        logger.error(
            "Invalid JSON from bKash (%s) | status=%s body=%s",
            context_label,
            response.status_code,
            response.text[:500],
        )
        raise BkashAPIError(
            f"bKash returned an invalid response during {context_label} "
            f"(HTTP {response.status_code})."
        ) from exc


def get_bkash_base_url(restaurant):
    return BKASH_SANDBOX_BASE_URL if restaurant.bkash_is_sandbox else BKASH_LIVE_BASE_URL


def get_bkash_token(restaurant):
    if not restaurant.has_bkash_credentials:
        raise BkashAPIError("bKash credentials are not configured for this restaurant.")

    url = f"{get_bkash_base_url(restaurant)}/tokenized/checkout/token/grant"
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "username": restaurant.bkash_username,
        "password": restaurant.bkash_password,
    }
    payload = {
        "app_key": restaurant.bkash_app_key,
        "app_secret": restaurant.bkash_app_secret,
    }
    response = requests.post(url, json=payload, headers=headers, timeout=20)
    response.raise_for_status()
    data = _parse_bkash_response(response, "token/grant")

    if data.get("statusCode") != "0000" or not data.get("id_token"):
        raise BkashAPIError(
            data.get("statusMessage") or "Failed to obtain bKash id_token."
        )
    return data["id_token"]


def create_bkash_payment(restaurant, id_token, amount, merchant_invoice_number, callback_url):
    url = f"{get_bkash_base_url(restaurant)}/tokenized/checkout/create"
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "authorization": id_token,
        "x-app-key": restaurant.bkash_app_key,
    }
    payload = {
        "mode": "0011",
        "payerReference": merchant_invoice_number,
        "callbackURL": callback_url,
        "amount": f"{amount:.2f}",
        "currency": "BDT",
        "intent": "sale",
        "merchantInvoiceNumber": merchant_invoice_number,
    }
    response = requests.post(url, json=payload, headers=headers, timeout=20)
    response.raise_for_status()
    return _parse_bkash_response(response, "checkout/create")


def execute_bkash_payment(restaurant, id_token, payment_id):
    url = f"{get_bkash_base_url(restaurant)}/tokenized/checkout/execute"
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "authorization": id_token,
        "x-app-key": restaurant.bkash_app_key,
    }
    payload = {"paymentID": payment_id}
    response = requests.post(url, json=payload, headers=headers, timeout=20)
    response.raise_for_status()
    return _parse_bkash_response(response, "checkout/execute")