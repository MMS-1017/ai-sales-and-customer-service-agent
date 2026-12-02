from __future__ import annotations

import base64
import io
import re
from unittest.mock import MagicMock, patch

import pytest

from app import create_app
from app.agent.nodes import (
    extract_comparison_products,
    extract_product_request,
    fetch_comparison_products,
    format_conversation_history,
    generate_response,
    understand_request,
)
from app.channels.base import bounded_http_get
from app.channels.dispatcher import get_webhook_deduplicator
from app.extensions import db
from app.models import Customer, KnowledgeDocument, MediaFile, Order, OrderItem, Product
from app.rag.ingestion import KnowledgeIngestionService
from app.rag.vectorstore import ChromaVectorStore
from app.schemas import ChannelType, UnifiedAgentResponse, sanitize_tool_result
from app.services.channel_service import WebhookDeduplicator
from app.services.knowledge_service import KnowledgeService
from app.services.media_service import MediaService
from app.services.order_service import OrderService
from app.services.product_service import ProductService


@pytest.fixture
def isolated_app(tmp_path):
    test_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "CHROMA_PATH": str(tmp_path / "chroma"),
            "MEDIA_STORAGE_DIR": str(tmp_path / "media"),
            "GROQ_API_KEY": None,
            "WAHA_WEBHOOK_SECRET": "",
            "ADMIN_USERNAME": "admin",
            "ADMIN_PASSWORD": "strong_test_password",
        }
    )
    with test_app.app_context():
        db.create_all()
        cust = Customer(name="Ahmed Hassan", email="ahmed@example.com")
        p1 = Product(
            name="Samsung Galaxy S24",
            description="Flagship Samsung smartphone.",
            price=699.99,
            category="Smartphones",
            stock_quantity=15,
            is_active=True,
        )
        p2 = Product(
            name="iPhone 15",
            description="Apple smartphone with USB-C.",
            price=799.99,
            category="Smartphones",
            stock_quantity=0,
            is_active=True,
        )
        db.session.add_all([cust, p1, p2])
        db.session.commit()
        yield test_app
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


def test_stock_redaction_nested_best_sellers_and_web_chat_dict():
    nested = {
        "success": True,
        "products": [
            {"product_id": 1, "product_name": "Buds", "stock_quantity": 42, "is_available": True}
        ],
    }
    sanitized = sanitize_tool_result(nested)
    assert "stock_quantity" not in sanitized["products"][0]
    assert sanitized["products"][0]["is_available"] is True

    resp = UnifiedAgentResponse(
        channel=ChannelType.WEB_CHAT.value,
        conversation_id="c1",
        customer_id=1,
        response="Here are the best sellers.",
        tool_result=nested,
    )
    web_payload = resp.to_web_chat_dict()
    assert "stock_quantity" not in web_payload["tool_result"]["products"][0]

    captured_prompts = []

    class InspectLLM:
        def invoke(self, prompt):
            captured_prompts.append(prompt)
            return type("Resp", (), {"content": "Top picks ready!"})()

    with patch("app.agent.nodes.get_llm", return_value=InspectLLM()):
        generate_response({"messages": ["best sellers"], "tool_result": nested, "retrieved_context": []})
        assert "stock_quantity" not in captured_prompts[0]
        assert "42" not in captured_prompts[0]


def test_order_insufficient_stock_does_not_leak_quantity(isolated_app):
    with isolated_app.app_context():
        result = OrderService.create_order(customer_id=1, product_id=1, quantity=999)
        assert result["success"] is False
        assert "stock" in result["error"].lower()
        assert "15" not in result["error"]


def test_media_rejects_svg_and_tiff_and_cleans_up_on_db_error(isolated_app, tmp_path):
    with isolated_app.app_context():
        with pytest.raises(ValueError, match="Unsupported image format"):
            MediaService.save_and_process(
                file_name="xss.svg",
                content=b"<svg onload=alert(1)></svg>",
                mime_type="image/svg+xml",
                media_type="image",
                customer_id=1,
                source="web_chat",
            )
        with pytest.raises(ValueError, match="Unsupported image format"):
            MediaService.save_and_process(
                file_name="photo.tiff",
                content=b"II*\x00",
                mime_type="image/tiff",
                media_type="image",
                customer_id=1,
                source="web_chat",
            )

        with patch.object(db.session, "commit", side_effect=RuntimeError("DB write error")):
            with pytest.raises(RuntimeError, match="DB write error"):
                MediaService.save_and_process(
                    file_name="photo.png",
                    content=b"\x89PNG\r\n\x1a\nfake",
                    mime_type="image/png",
                    media_type="image",
                    customer_id=1,
                    source="web_chat",
                )
        images_dir = tmp_path / "media" / "images"
        assert list(images_dir.glob("*")) == []


def test_media_honors_app_config_over_class_defaults(isolated_app):
    with isolated_app.app_context():
        with patch("app.services.media_service.Config.GROQ_API_KEY", "should_not_be_used"):
            with pytest.raises(RuntimeError, match="GROQ_API_KEY is required"):
                MediaService.describe_image(b"\x89PNG", "image/png")


def test_media_info_omits_server_file_path(isolated_app):
    client = isolated_app.test_client()
    with isolated_app.app_context():
        rec, _ = MediaService.save_and_process(
            file_name="test.png",
            content=b"\x89PNG\r\n\x1a\nimg",
            mime_type="image/png",
            media_type="image",
            customer_id=1,
            source="web_chat",
        )
        media_id = rec.id

    res_info = client.get(f"/api/media/{media_id}/info")
    assert res_info.status_code == 200
    assert "file_path" not in res_info.get_json()["media"]

    res_list = client.get("/api/media?customer_id=1")
    assert res_list.status_code == 200
    assert "file_path" not in res_list.get_json()["media"][0]


def test_bounded_http_get_enforces_scheme_and_max_bytes():
    with pytest.raises(ValueError, match="Unsupported or invalid"):
        bounded_http_get("file:///etc/passwd")

    fake_resp = MagicMock()
    fake_resp.__enter__.return_value = fake_resp
    fake_resp.__exit__.return_value = False
    fake_resp.headers = {"Content-Type": "image/jpeg"}
    fake_resp.iter_content.return_value = [b"a" * 600, b"b" * 600]

    fake_session = MagicMock()
    fake_session.get.return_value = fake_resp

    with pytest.raises(ValueError, match="exceeds maximum allowed size"):
        bounded_http_get("https://example.com/big.jpg", max_bytes=1000, session=fake_session)


def test_agent_llm_failure_fallbacks_and_dict_history(isolated_app):
    formatted = format_conversation_history([
        {"role": "user", "content": "Hi"},
        {"role": "admin", "content": "Hello from support"},
        {"role": "assistant", "content": "How can I help?"},
    ])
    assert "Customer: Hi" in formatted
    assert "Admin: Hello from support" in formatted
    assert "Agent: How can I help?" in formatted

    with patch("app.agent.nodes.get_llm", side_effect=RuntimeError("Groq 503")):
        res_intent = understand_request({"messages": ["Hello"]})
        assert res_intent["intent"] == "unknown"
        assert "temporarily unable" in res_intent["error"].lower()

        res_prod = extract_product_request({"messages": ["Buy Galaxy"]})
        assert "couldn't process" in res_prod["error"].lower()

        res_cmp = extract_comparison_products({"messages": ["Compare S24 and iPhone 15"]})
        assert "couldn't process" in res_cmp["error"].lower()

        res_gen = generate_response({"messages": ["Hi"], "retrieved_context": []})
        assert "temporarily unable" in res_gen["response"].lower()


def test_best_sellers_category_synonyms_and_comparison_path(isolated_app):
    with isolated_app.app_context():
        order = Order(customer_id=1, status="confirmed", total_price=699.99)
        order.items.append(OrderItem(product_id=1, quantity=2, unit_price=699.99))
        db.session.add(order)
        db.session.commit()

        results = ProductService.get_best_sellers(category="phones")
        assert len(results) == 2
        assert results[0][0].name == "Samsung Galaxy S24"

        cmp_res = fetch_comparison_products(
            {"comparison_product_names": ["Samsung Galaxy S24", "iPhone 15"]}
        )
        assert len(cmp_res["comparison_products"]) == 2
        assert cmp_res["comparison_products"][0]["is_available"] is True
        assert cmp_res["comparison_products"][1]["is_available"] is False


def test_rag_empty_search_chunk_validation_and_delete_rollback(isolated_app, tmp_path):
    store = ChromaVectorStore(path=str(tmp_path / "empty_chroma"), collection_name="empty_test")
    res = store.search([0.1, 0.2, 0.3], top_k=3)
    assert res == {"documents": [[]], "metadatas": [[]], "distances": [[]]}

    with pytest.raises(ValueError, match="chunk_overlap"):
        KnowledgeIngestionService(MagicMock(), store, chunk_size=100, chunk_overlap=100)

    with isolated_app.app_context():
        create_res = KnowledgeService.create_document(
            title="Warranty",
            content="One year limited warranty on electronics.",
            category="warranty",
        )
        assert create_res["success"] is True
        doc_id = create_res["document_id"]

        with patch.object(db.session, "commit", side_effect=RuntimeError("Commit failed")):
            del_res = KnowledgeService.delete_document(doc_id)
            assert del_res["success"] is False

        # Vector chunks must still exist after failed DB delete commit
        assert len(KnowledgeService._get_ingestion_service().vector_store.get_document_ids(doc_id)) >= 1


def test_shared_deduplicator_and_ttl_and_safe_500(isolated_app):
    assert get_webhook_deduplicator("whatsapp") is get_webhook_deduplicator("wa")
    dedup = WebhookDeduplicator(maxsize=10, ttl_seconds=0.01)
    assert dedup.is_duplicate("msg_1") is False
    assert dedup.is_duplicate("msg_1") is True

    client = isolated_app.test_client()
    with patch("app.services.channel_service.ChannelService.process_message", side_effect=RuntimeError("SECRET_DB_URI")):
        res = client.post("/api/chat", json={"message": "Hello", "customer_id": 1})
        assert res.status_code == 500
        assert "SECRET_DB_URI" not in res.get_json()["error"]
        assert res.get_json()["error"] == "Message processing failed."


def test_admin_auth_and_csrf_strict_enforcement(isolated_app):
    isolated_app.config["ADMIN_AUTH_STRICT"] = True
    isolated_app.config["ADMIN_CSRF_STRICT"] = True
    client = isolated_app.test_client()

    # Unauthenticated -> 401
    assert client.get("/admin/products").status_code == 401

    creds = base64.b64encode(b"admin:strong_test_password").decode("ascii")
    headers = {"Authorization": f"Basic {creds}"}

    page = client.get("/admin/products", headers=headers)
    assert page.status_code == 200
    match = re.search(r'name="csrf_token" value="([0-9a-f]+)"', page.data.decode("utf-8"))
    assert match is not None
    csrf_token = match.group(1)

    # POST without CSRF token -> 403
    bad_post = client.post(
        "/admin/products/create",
        headers=headers,
        data={
            "name": "Test Mouse",
            "description": "Wireless mouse",
            "category": "Accessories",
            "price": "29.99",
            "stock_quantity": "10",
        },
    )
    assert bad_post.status_code == 403

    # POST with valid CSRF token -> 302
    good_post = client.post(
        "/admin/products/create",
        headers=headers,
        data={
            "csrf_token": csrf_token,
            "name": "Test Mouse",
            "description": "Wireless mouse",
            "category": "Accessories",
            "price": "29.99",
            "stock_quantity": "10",
        },
        follow_redirects=False,
    )
    assert good_post.status_code == 302
