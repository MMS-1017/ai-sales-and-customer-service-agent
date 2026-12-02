from datetime import timezone as _utc
import logging
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.routes import generate_csrf_token, register_routes

from flask import Flask

from app.config import Config
from app.extensions import db
from app.models import (
    Conversation,
    Customer,
    CustomerChannelIdentity,
    KnowledgeDocument,
    MediaFile,
    Message,
    MessageAttachment,
    Order,
    OrderItem,
    Product,
    ensure_schema_columns,
)

# Blueprints responsible for routes

logger = logging.getLogger(__name__)


def create_app(test_config=None):
    
    app = Flask(
        __name__,
        template_folder="views/templates",
        static_folder="views/static",
    )

    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    if not app.config.get("TESTING"):
        if app.config.get("SECRET_KEY") == "dev-secret-key":
            logger.warning("FLASK_SECRET_KEY is using the default development secret.")
        if app.config.get("ADMIN_AUTH_ENABLED", True) and app.config.get("ADMIN_PASSWORD") == "admin123":
            logger.warning("ADMIN_PASSWORD is using the default password; change it in production.")

    register_routes(app)

    # Connect to database through SQLAlchemy
    db.init_app(app)

    # Specify time zone to display history
    timezone_name = app.config.get("DISPLAY_TIMEZONE")

    try:
        timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, KeyError, TypeError, ValueError):
        logger.warning("Invalid timezone: %s. Falling back to UTC.", timezone_name)
        timezone = ZoneInfo("UTC")

    # Create and register a timezone function as a Jinja filter
    def localtime_filter(dt, fmt="%Y-%m-%d %H:%M"):
        if dt is None:
            return ""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_utc.utc)
        return dt.astimezone(timezone).strftime(fmt)

    app.jinja_env.filters["localtime"] = localtime_filter
    app.jinja_env.globals["csrf_token"] = generate_csrf_token

    # Initialize database
    with app.app_context():
        try:
            db.create_all()
            ensure_schema_columns()
        except Exception as exc:
            logger.warning("db.create_all() failed: %s", exc)

    return app