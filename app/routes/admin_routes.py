from decimal import Decimal, InvalidOperation
import hmac
import logging
import secrets
from urllib.parse import urlsplit

from flask import Blueprint, current_app, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import or_
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import Conversation, Customer, KnowledgeDocument, Message, Order, OrderItem, Product
from app.services import ChannelService, ConversationService, CustomerIdentityService, KnowledgeService
from app.services.identity_service import CustomerNotFoundError, IdentityConflictError

logger = logging.getLogger(__name__)
admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def generate_csrf_token() -> str:
    """Return or initialize the per-session CSRF token for admin POST forms."""
    token = session.get("_admin_csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["_admin_csrf_token"] = token
    return token


def _parse_product_form(form) -> tuple[dict | None, tuple[str, int] | None]:
    name = form.get("name", "").strip()
    description = form.get("description", "").strip()
    category = form.get("category", "").strip()
    price = form.get("price", "").strip()
    stock_quantity = form.get("stock_quantity", "").strip()

    if not all([name, description, category, price, stock_quantity]):
        return None, ("All fields are required.", 400)

    try:
        price_value = Decimal(price)
        stock_value = int(stock_quantity)
    except (InvalidOperation, ValueError):
        return None, ("Price must be a valid number and stock must be a valid integer.", 400)

    if price_value < 0:
        return None, ("Price cannot be negative.", 400)

    if stock_value < 0:
        return None, ("Stock quantity cannot be negative.", 400)

    return {
        "name": name,
        "description": description,
        "category": category,
        "price": price_value,
        "stock_quantity": stock_value,
    }, None


@admin_bp.before_request
def require_admin_auth():
    is_testing = current_app.config.get("TESTING", False)
    auth_enabled = current_app.config.get("ADMIN_AUTH_ENABLED", True)

    if auth_enabled and not (is_testing and not current_app.config.get("ADMIN_AUTH_STRICT")):
        auth = request.authorization
        admin_user = str(current_app.config.get("ADMIN_USERNAME", "admin"))
        admin_pass = str(current_app.config.get("ADMIN_PASSWORD", "admin123"))
        valid_user = bool(auth and auth.username is not None and hmac.compare_digest(
            auth.username.encode("utf-8"), admin_user.encode("utf-8")
        ))
        valid_pass = bool(auth and auth.password is not None and hmac.compare_digest(
            auth.password.encode("utf-8"), admin_pass.encode("utf-8")
        ))
        if not (valid_user and valid_pass):
            return (
                "Unauthorized: Admin login required",
                401,
                {"WWW-Authenticate": 'Basic realm="Admin Access Required"'},
            )

    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        csrf_required = auth_enabled and not (is_testing and not current_app.config.get("ADMIN_CSRF_STRICT"))
        if csrf_required:
            expected = session.get("_admin_csrf_token") or ""
            submitted = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
            if not expected or not hmac.compare_digest(str(submitted), str(expected)):
                return "Forbidden: Invalid or missing CSRF token.", 403


@admin_bp.get("/")
def dashboard():
    stats = {
        "products": Product.query.count(),
        "orders": Order.query.count(),
        "customers": Customer.query.count(),
        "conversations": Conversation.query.count(),
        "knowledge_documents": KnowledgeDocument.query.count(),
    }

    return render_template("dashboard.html", stats=stats)


# =========================
# Products
# =========================

@admin_bp.get("/products")
def products():
    products = Product.query.order_by(Product.id).all()

    return render_template(
        "products.html",
        products=products,
    )


@admin_bp.post("/products/create")
def create_product():
    fields, err = _parse_product_form(request.form)
    if err:
        return err

    try:
        product = Product(**fields, is_active=True)
        db.session.add(product)
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("Failed to create product")
        return "Failed to create product.", 400

    return redirect(url_for("admin.products"))


@admin_bp.post("/products/<int:product_id>/edit")
def edit_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        return "Product not found.", 404

    fields, err = _parse_product_form(request.form)
    if err:
        return err

    try:
        product.name = fields["name"]
        product.description = fields["description"]
        product.category = fields["category"]
        product.price = fields["price"]
        product.stock_quantity = fields["stock_quantity"]
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("Failed to update product id=%s", product_id)
        return "Failed to update product.", 400

    return redirect(url_for("admin.products"))


@admin_bp.post("/products/<int:product_id>/deactivate")
def deactivate_product(product_id):
    product = db.session.get(Product, product_id)

    if not product:
        return "Product not found.", 404

    product.is_active = False
    db.session.commit()

    return redirect(url_for("admin.products"))

# =========================
# Orders
# =========================

@admin_bp.get("/orders")
def orders():
    orders = (
        Order.query.options(
            joinedload(Order.customer),
            selectinload(Order.items).joinedload(OrderItem.product),
        )
        .order_by(Order.created_at.desc())
        .limit(200)
        .all()
    )

    return render_template(
        "orders.html",
        orders=orders,
    )

# =========================
# Customers
# =========================

@admin_bp.get("/customers")
def customers():
    customers = (
        Customer.query.options(
            selectinload(Customer.channel_identities),
            selectinload(Customer.conversations),
            selectinload(Customer.orders),
        )
        .order_by(Customer.created_at.desc())
        .limit(200)
        .all()
    )

    return render_template(
        "customers.html",
        customers=customers,
    )


@admin_bp.post("/customers/link-identity")
def link_customer_identity():
    raw_customer_id = request.form.get("customer_id", "").strip()
    channel = request.form.get("channel", "").strip()
    external_user_id = request.form.get("external_user_id", "").strip()
    channel_account_id = request.form.get("channel_account_id", "").strip()

    try:
        customer_id = int(raw_customer_id)
    except ValueError:
        return "Customer ID must be an integer.", 400

    try:
        CustomerIdentityService.link_identity(
            customer_id=customer_id,
            channel=channel,
            external_user_id=external_user_id,
            channel_account_id=channel_account_id,
            verified=True,
        )
    except CustomerNotFoundError as exc:
        return str(exc), 404
    except (IdentityConflictError, ValueError) as exc:
        return str(exc), 400

    return redirect(url_for("admin.customers"))


# =========================
# Omnichannel Conversations
# =========================

@admin_bp.get("/conversations")
def conversations():
    selected_channel = request.args.get("channel", "").strip().lower()
    raw_customer_id = request.args.get("customer_id", "").strip()
    search_query = request.args.get("q", "").strip()

    query = Conversation.query.options(
        joinedload(Conversation.customer),
        selectinload(Conversation.messages),
    )

    if selected_channel:
        query = query.filter(Conversation.channel == selected_channel)

    selected_customer_id = None
    if raw_customer_id:
        try:
            selected_customer_id = int(raw_customer_id)
            query = query.filter(Conversation.customer_id == selected_customer_id)
        except ValueError:
            selected_customer_id = None

    if search_query:
        like_pattern = f"%{search_query}%"
        query = query.filter(
            or_(
                Conversation.external_conversation_id.ilike(like_pattern),
                Conversation.customer.has(
                    or_(
                        Customer.name.ilike(like_pattern),
                        Customer.email.ilike(like_pattern),
                    )
                ),
                Conversation.messages.any(Message.content.ilike(like_pattern)),
            )
        )

    convs = (
        query
        .order_by(Conversation.last_message_at.desc(), Conversation.id.desc())
        .limit(200)
        .all()
    )

    db_channels = {
        row[0] for row in db.session.query(Conversation.channel).distinct().all() if row[0]
    }
    channels = sorted({"web_chat", "whatsapp", "facebook"} | db_channels)

    return render_template(
        "conversations.html",
        conversations=convs,
        channels=channels,
        selected_channel=selected_channel,
        selected_customer_id=selected_customer_id,
        search_query=search_query,
    )


@admin_bp.get("/conversations/<int:conversation_id>")
def conversation_detail(conversation_id: int):
    conv = (
        Conversation.query.options(
            joinedload(Conversation.customer).selectinload(Customer.channel_identities),
            selectinload(Conversation.messages).selectinload(Message.attachments),
        )
        .filter(Conversation.id == conversation_id)
        .first()
    )
    if not conv:
        return "Conversation not found.", 404

    other_conversations = (
        Conversation.query.options(selectinload(Conversation.messages))
        .filter(
            Conversation.customer_id == conv.customer_id,
            Conversation.id != conv.id,
        )
        .order_by(Conversation.last_message_at.desc(), Conversation.id.desc())
        .all()
    )

    return render_template(
        "conversation_detail.html",
        conversation=conv,
        other_conversations=other_conversations,
        delivery_status=request.args.get("delivery_status", ""),
        delivery_error=request.args.get("delivery_error", ""),
    )


@admin_bp.post("/conversations/<int:conversation_id>/toggle-mode")
def toggle_conversation_mode(conversation_id: int):
    conv = db.session.get(Conversation, conversation_id)
    if not conv:
        return "Conversation not found.", 404

    requested_mode = (request.form.get("mode") or "").strip().lower()
    if requested_mode in ConversationService.VALID_RESPONSE_MODES:
        next_mode = requested_mode
    else:
        next_mode = "admin" if (conv.response_mode or "agent") == "agent" else "agent"

    ConversationService.set_response_mode(conv, next_mode)

    next_url = (request.form.get("next") or "").strip()
    parsed = urlsplit(next_url)
    if not parsed.scheme and not parsed.netloc and parsed.path.startswith("/admin/conversations"):
        return redirect(next_url)
    return redirect(url_for("admin.conversation_detail", conversation_id=conv.id))


@admin_bp.post("/conversations/<int:conversation_id>/reply")
def reply_to_conversation(conversation_id: int):
    conv = db.session.get(Conversation, conversation_id)
    if not conv:
        return "Conversation not found.", 404

    message_text = (request.form.get("message") or "").strip()
    if not message_text:
        return "Reply message cannot be empty.", 400

    result = ChannelService.send_admin_reply(conv, message_text)
    if not result.success:
        return redirect(
            url_for(
                "admin.conversation_detail",
                conversation_id=conv.id,
                delivery_status=result.delivery_status,
                delivery_error=result.error or "Delivery failed",
            )
        )

    return redirect(url_for("admin.conversation_detail", conversation_id=conv.id))


@admin_bp.get("/conversations/<int:conversation_id>/messages")
def conversation_messages_json(conversation_id: int):
    conv = db.session.get(Conversation, conversation_id)
    if not conv:
        return jsonify({"success": False, "error": "Conversation not found."}), 404

    try:
        after_id = int(request.args.get("after_id") or 0)
    except ValueError:
        after_id = 0

    new_messages = (
        Message.query.options(selectinload(Message.attachments))
        .filter(Message.conversation_id == conv.id, Message.id > after_id)
        .order_by(Message.id.asc())
        .all()
    )
    localtime = current_app.jinja_env.filters["localtime"]

    return jsonify(
        {
            "success": True,
            "response_mode": conv.response_mode or "agent",
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "delivery_status": m.delivery_status,
                    "external_message_id": m.external_message_id,
                    "created_at_display": localtime(m.created_at),
                    "attachments": [
                        {
                            "media_type": att.media_type,
                            "file_name": att.file_name,
                            "media_url": url_for("media.get_media_file", media_id=att.media_file_id)
                            if att.media_file_id
                            else None,
                            "download_url": url_for("media.get_media_file", media_id=att.media_file_id, download=1)
                            if att.media_file_id
                            else None,
                            "external_url": att.external_url,
                        }
                        for att in m.attachments
                    ],
                }
                for m in new_messages
            ],
        }
    )

# =========================
# Knowledge Documents
# =========================

@admin_bp.get("/knowledge")
def knowledge():

    documents = KnowledgeService.list_documents()
    return render_template("knowledge.html", documents=documents)


@admin_bp.post("/knowledge/create")
def create_knowledge():

    title = request.form.get("title", "")
    content = request.form.get("content", "")
    category = request.form.get("category", "")
    source = request.form.get("source", "")

    result = KnowledgeService.create_document(
        title=title,
        content=content,
        category=category,
        source=source,
    )

    if not result["success"]:
        return result["error"], 400

    return redirect(url_for("admin.knowledge"))


@admin_bp.post("/knowledge/<int:document_id>/edit")
def edit_knowledge(document_id):

    title = request.form.get("title", "")
    content = request.form.get("content", "")
    category = request.form.get("category", "")
    source = request.form.get("source", "")

    result = KnowledgeService.update_document(
        document_id=document_id,
        title=title,
        content=content,
        category=category,
        source=source,
    )

    if not result["success"]:
        return result["error"], 400

    return redirect(url_for("admin.knowledge"))


@admin_bp.post("/knowledge/<int:document_id>/delete")
def delete_knowledge(document_id):

    result = KnowledgeService.delete_document(document_id)

    if not result["success"]:
        return result["error"], 404

    return redirect(url_for("admin.knowledge"))
