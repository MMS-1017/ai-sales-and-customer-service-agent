import hashlib
import hmac
import logging

from flask import current_app, has_app_context
import requests

from app.config import Config, get_config

logger = logging.getLogger(__name__)
_http_session = requests.Session()


class FacebookService:

    @staticmethod
    def verify_signature(raw_body, signature, *, allow_unconfigured: bool = True):
        secret = Config.FACEBOOK_APP_SECRET
        if not secret and has_app_context():
            secret = current_app.config.get("FACEBOOK_APP_SECRET")

        if not secret:
            if allow_unconfigured:
                logger.warning("FACEBOOK_APP_SECRET is not configured; webhook signature check skipped.")
                return True
            logger.error("FACEBOOK_APP_SECRET is missing and REQUIRE_WEBHOOK_SECRETS is enabled.")
            return False

        if not signature or not signature.startswith("sha256="):
            return False

        expected = hmac.new(
            secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()

        received = signature.split("=", 1)[1]
        return hmac.compare_digest(expected, received)

    @staticmethod
    def send_message(recipient_id, message):
        access_token = get_config("FACEBOOK_PAGE_ACCESS_TOKEN")
        if not access_token:
            raise RuntimeError("FACEBOOK_PAGE_ACCESS_TOKEN is not configured.")

        page_id = get_config("FACEBOOK_PAGE_ID")
        if not page_id:
            raise RuntimeError("FACEBOOK_PAGE_ID is not configured.")

        graph_version = get_config("FACEBOOK_GRAPH_VERSION", Config.FACEBOOK_GRAPH_VERSION)
        url = f"https://graph.facebook.com/{graph_version}/{page_id}/messages"

        payload = {
            "recipient": {"id": recipient_id},
            "messaging_type": "RESPONSE",
            "message": {"text": message},
        }

        response = _http_session.post(
            url,
            params={"access_token": access_token},
            json=payload,
            timeout=15,
        )

        response.raise_for_status()
        return response.json()