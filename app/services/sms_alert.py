"""
SMS delivery for MAIMS weather alerts via Africa's Talking.
Sandbox mode: no credit card required, messages appear in the AT Inbox.
Production: set AT_USERNAME to your real username + top up account.
"""
from flask import current_app

try:
    import africastalking
    AT_AVAILABLE = True
except ImportError:
    AT_AVAILABLE = False


def _client():
    if not AT_AVAILABLE:
        return None
    username = current_app.config.get("AT_USERNAME")
    api_key = current_app.config.get("AT_API_KEY")
    if not username or not api_key:
        return None
    africastalking.initialize(username, api_key)
    return africastalking.SMS


def send_sms(to_phone: str, message: str) -> dict:
    if not current_app.config.get("AT_SMS_ENABLED"):
        return {"status": "disabled"}

    client = _client()
    if client is None:
        return {"status": "not_configured"}

    sender = current_app.config.get("AT_SENDER_ID") or None
    try:
        response = client.send(message, [to_phone], sender_id=sender)
        return {"status": "ok", "raw": response}
    except Exception as e:
        current_app.logger.warning("SMS to %s failed: %s", to_phone, e)
        return {"status": "error", "error": str(e)}