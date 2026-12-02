import logging

import requests

from app.channels.base import bounded_http_get
from app.config import Config, get_config

logger = logging.getLogger(__name__)
_http_session = requests.Session()


class WahaService:
    @staticmethod
    def _headers():
        base_url = get_config("WAHA_BASE_URL")
        api_key = get_config("WAHA_API_KEY")
        if not base_url or not api_key:
            raise RuntimeError("WAHA_BASE_URL and WAHA_API_KEY must be configured")
        return {"X-Api-Key": api_key}

    @staticmethod
    def resolve_lid(lid: str) -> str | None:
        """Resolve a WhatsApp '@lid' privacy identifier to a standard '@c.us' phone JID via WAHA Lids API."""
        if not lid:
            return None
        clean_lid = lid.strip()
        headers = WahaService._headers()
        session = get_config("WAHA_SESSION", Config.WAHA_SESSION) or "default"
        base_url = str(get_config("WAHA_BASE_URL")).rstrip("/")

        variants = [clean_lid, clean_lid.split("@")[0]]
        for variant in variants:
            url = f"{base_url}/api/{session}/lids/{variant}"
            try:
                res = _http_session.get(url, headers=headers, timeout=6)
                if res.status_code == 200:
                    data = res.json()
                    if isinstance(data, dict):
                        resolved = data.get("chatId") or data.get("pn") or data.get("phoneNumber") or data.get("id")
                    elif isinstance(data, str):
                        resolved = data
                    else:
                        resolved = None

                    if resolved and isinstance(resolved, str):
                        resolved = resolved.strip()
                        if resolved.endswith("@s.whatsapp.net"):
                            return resolved.replace("@s.whatsapp.net", "@c.us")
                        if resolved.endswith("@c.us"):
                            return resolved
                        if "@" not in resolved:
                            return f"{resolved}@c.us"
            except Exception as err:
                logger.debug("WAHA Lids API resolution attempt failed for %s: %s", variant, err)

        return None

    @staticmethod
    def send_text(chat_id: str, text: str, reply_to: str | None = None):
        if chat_id.endswith("@s.whatsapp.net"):
            chat_id = chat_id.replace("@s.whatsapp.net", "@c.us")
        elif chat_id.endswith("@lid"):
            resolved = WahaService.resolve_lid(chat_id)
            if resolved:
                chat_id = resolved

        base_url = str(get_config("WAHA_BASE_URL")).rstrip("/")
        session = get_config("WAHA_SESSION", Config.WAHA_SESSION) or "default"
        url = f"{base_url}/api/sendText"
        payload = {"session": session, "chatId": chat_id, "text": text}
        if reply_to:
            payload["reply_to"] = str(reply_to)

        headers = {**WahaService._headers(), "Content-Type": "application/json"}
        response = _http_session.post(url, json=payload, headers=headers, timeout=20)

        # Retry without reply_to if the WAHA engine rejects reply quoting with 422
        if response.status_code == 422 and reply_to:
            logger.warning("WAHA 422 with reply_to for %s; retrying without reply_to", chat_id)
            payload.pop("reply_to", None)
            response = _http_session.post(url, json=payload, headers=headers, timeout=20)

        if response.status_code != 200:
            logger.error("WAHA sendText error (%s) for %s: %s", response.status_code, chat_id, response.text)

        response.raise_for_status()
        return response.json() if response.content else {"success": True}

    @staticmethod
    def get_session_info():
        """Fetch status of all sessions from WAHA for diagnostics."""
        base_url = str(get_config("WAHA_BASE_URL") or "").rstrip("/")
        url = f"{base_url}/api/sessions"
        try:
            res = _http_session.get(url, headers=WahaService._headers(), timeout=5)
            if res.status_code == 200:
                return res.json()
        except Exception as e:
            return [{"error": str(e)}]
        return []

    @staticmethod
    def download_media(message: dict):
        """Download media exposed by WAHA webhook payloads with bounded streaming."""
        media = message.get("media") or {}
        url = media.get("url") or message.get("mediaUrl")
        headers = WahaService._headers()
        max_mb = max(
            int(get_config("MEDIA_MAX_IMAGE_MB", Config.MEDIA_MAX_IMAGE_MB)),
            int(get_config("MEDIA_MAX_AUDIO_MB", Config.MEDIA_MAX_AUDIO_MB)),
        )
        max_bytes = max_mb * 1024 * 1024

        if url:
            content, content_type = bounded_http_get(
                url,
                headers=headers,
                timeout=60,
                max_bytes=max_bytes,
                session=_http_session,
            )
            return (
                content,
                media.get("mimetype") or media.get("mimeType") or content_type,
                media.get("filename") or media.get("fileName"),
            )

        message_id = message.get("id")
        if message_id:
            base_url = str(get_config("WAHA_BASE_URL")).rstrip("/")
            session = get_config("WAHA_SESSION", Config.WAHA_SESSION) or "default"
            url = f"{base_url}/api/{session}/messages/{message_id}/media"
            content, content_type = bounded_http_get(
                url,
                headers=headers,
                timeout=60,
                max_bytes=max_bytes,
                session=_http_session,
            )
            return content, content_type, None
        raise ValueError("WAHA webhook did not include a downloadable media URL or message id.")
