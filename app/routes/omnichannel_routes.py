from flask import Blueprint, request

from app.channels.dispatcher import handle_channel_request

omnichannel_bp = Blueprint("omnichannel", __name__)


@omnichannel_bp.post("/webhooks/channel/<channel_name>")
def generic_channel_webhook(channel_name: str):
    """Dynamic route enabling newly registered channels without adding route boilerplate."""
    return handle_channel_request(channel_name, request)
