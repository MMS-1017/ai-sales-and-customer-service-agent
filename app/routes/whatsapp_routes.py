from flask import Blueprint, request

from app.channels.dispatcher import get_webhook_deduplicator, handle_channel_request
from app.channels.whatsapp_adapter import (  # Re-exported for compatibility
    normalize_whatsapp_jid as _normalize_jid,
    resolve_whatsapp_chat_id as _resolve_whatsapp_chat_id,
)
from app.schemas import ChannelType

whatsapp_bp = Blueprint("whatsapp", __name__)
webhook_deduplicator = get_webhook_deduplicator(ChannelType.WHATSAPP.value)


@whatsapp_bp.post("/webhooks/whatsapp")
@whatsapp_bp.post("/webhooks/whatsapp/")
def whatsapp_webhook():
    """Handle inbound WhatsApp webhook events."""
    return handle_channel_request(
        ChannelType.WHATSAPP.value,
        request,
        deduplicator=webhook_deduplicator,
    )
