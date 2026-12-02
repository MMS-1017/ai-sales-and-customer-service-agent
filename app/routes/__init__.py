from flask import Flask

from app.routes.admin_routes import admin_bp, generate_csrf_token
from app.routes.chat_routes import chat_bp
from app.routes.facebook_routes import facebook_bp
from app.routes.main_routes import main_bp
from app.routes.media_routes import media_bp
from app.routes.omnichannel_routes import omnichannel_bp
from app.routes.whatsapp_routes import whatsapp_bp

ALL_BLUEPRINTS = (
    main_bp,
    chat_bp,
    admin_bp,
    facebook_bp,
    whatsapp_bp,
    media_bp,
    omnichannel_bp,
)


def register_routes(app: Flask) -> None:
    """Register all HTTP route blueprints on the Flask application."""
    for bp in ALL_BLUEPRINTS:
        app.register_blueprint(bp)


__all__ = [
    "ALL_BLUEPRINTS",
    "admin_bp",
    "chat_bp",
    "facebook_bp",
    "generate_csrf_token",
    "main_bp",
    "media_bp",
    "omnichannel_bp",
    "register_routes",
    "whatsapp_bp",
]
