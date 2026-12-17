"""Automatic SMS from the shop's own SIM.

Uses the free, open-source "SMS Gateway for Android" app in Local Server mode:
the phone (with the shop's SIM) is on the shop Wi-Fi and accepts
POST http://<phone>:8080/message with basic authentication. No paid service and
no internet service is involved. "Sent" here means the phone accepted the SMS for
sending; it is never reported as delivered.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request

from . import settings
from .errors import ServiceError

TIMEOUT_SECONDS = 8


class SmsError(ServiceError):
    pass


def is_enabled() -> bool:
    s = settings.get_many(["sms.enabled", "sms.gateway_url"])
    return bool(s["sms.enabled"] and s["sms.gateway_url"])


def send(phone_e164: str, text: str) -> str:
    """Hand one SMS to the shop phone. Returns the phone app's message id."""
    s = settings.get_many(["sms.gateway_url", "sms.username", "sms.password"])
    if not s["sms.gateway_url"]:
        raise SmsError("SMS phone address is not set in Settings.")
    url = s["sms.gateway_url"].rstrip("/") + "/message"
    body = json.dumps({"textMessage": {"text": text}, "phoneNumbers": [phone_e164]}).encode()
    token = base64.b64encode(f"{s['sms.username']}:{s['sms.password']}".encode()).decode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Basic {token}"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # local network only, never a proxy
    try:
        with opener.open(req, timeout=TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            raise SmsError("The shop phone refused the username or password. Check Settings.") from None
        raise SmsError(f"The shop phone answered with error {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise SmsError("Could not reach the shop phone. Is it on, on the same Wi-Fi, with the app's "
                       "Local Server switched on?") from None
    except ValueError:
        raise SmsError("The shop phone gave an answer the app did not understand.") from None
    return str(data.get("id") or "")
