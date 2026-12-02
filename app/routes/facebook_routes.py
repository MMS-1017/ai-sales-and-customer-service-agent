from flask import Blueprint, request

from app.channels.dispatcher import get_webhook_deduplicator, handle_channel_request
from app.channels.messenger_adapter import MessengerAdapter
from app.schemas import ChannelType

webhook_deduplicator = get_webhook_deduplicator(ChannelType.MESSENGER.value)

facebook_bp = Blueprint(
    "facebook",
    __name__,
)


@facebook_bp.get("/webhooks/facebook")
def verify_facebook_webhook():
    """Verify the Meta webhook subscription challenge."""
    adapter = MessengerAdapter()
    return adapter.verify_subscription_challenge(request)


@facebook_bp.post("/webhooks/facebook")
def facebook_webhook():
    """Handle inbound Facebook Messenger webhook events."""
    return handle_channel_request(
        ChannelType.MESSENGER.value,
        request,
        deduplicator=webhook_deduplicator,
    )
