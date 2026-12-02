import hashlib
import math
import os
import re
from unittest.mock import MagicMock

import pytest

from app import create_app
from app.extensions import db
from app.models import Customer, Product


class DeterministicEmbeddingService:
    """Fast, offline word+prefix hash embedder (384-dim) for isolated RAG tests."""

    DIM = 384
    _STOPWORDS = frozenset({"a", "an", "the", "to", "of", "in", "on", "is", "are", "do", "i", "you", "can", "have", "how"})

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.DIM
        cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
        tokens = [t for t in cleaned.split() if t not in self._STOPWORDS] or cleaned.split()
        features: list[tuple[str, float]] = []
        for tok in tokens:
            features.append((f"w:{tok}", 2.0))
            if len(tok) >= 4:
                features.append((f"p:{tok[:5]}", 1.5))
        for feat, weight in features:
            idx = int(hashlib.md5(feat.encode("utf-8")).hexdigest(), 16) % self.DIM
            vec[idx] += weight
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


@pytest.fixture(autouse=True)
def mock_embedding_service(monkeypatch):
    from app.rag.embeddings import get_embedding_service

    get_embedding_service.cache_clear()
    fake = DeterministicEmbeddingService()
    monkeypatch.setattr("app.rag.embeddings.EmbeddingService", lambda _model: fake)
    monkeypatch.setattr("app.rag.embeddings.get_embedding_service", lambda _model: fake)
    monkeypatch.setattr("app.services.knowledge_service.get_embedding_service", lambda _model: fake)
    monkeypatch.setattr("app.agent.nodes.get_embedding_service", lambda _model: fake)
    return fake


@pytest.fixture
def app(tmp_path, monkeypatch):
    test_database_url = os.getenv("TEST_DATABASE_URL")

    if not test_database_url:
        raise RuntimeError("TEST_DATABASE_URL is not configured.")

    chroma_dir = str(tmp_path / "chroma")
    media_dir = str(tmp_path / "media")
    monkeypatch.setattr("app.config.Config.CHROMA_PATH", chroma_dir)
    monkeypatch.setattr("app.config.Config.MEDIA_STORAGE_DIR", media_dir)

    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": test_database_url,
            "CHROMA_PATH": chroma_dir,
            "MEDIA_STORAGE_DIR": media_dir,
            "GROQ_API_KEY": None,
        }
    )

    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.create_all()

        customer = Customer(
            name="Ahmed Hassan",
            email="ahmed@test.com",
        )

        samsung = Product(
            name="Samsung Galaxy S24",
            description="Samsung Galaxy S24 smartphone.",
            price=699.99,
            category="Smartphones",
            stock_quantity=15,
            is_active=True,
        )

        iphone = Product(
            name="iPhone 15",
            description="Apple iPhone 15 smartphone.",
            price=799.99,
            category="Smartphones",
            stock_quantity=10,
            is_active=True,
        )

        db.session.add_all([customer, samsung, iphone])
        db.session.commit()

        yield app

        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


class FakeStructuredLLM:
    def invoke(self, prompt):
        from app.agent.nodes import ProductRequest

        prompt_lower = prompt.lower()

        quantity = None

        if "buy 2" in prompt_lower:
            quantity = 2
        elif "buy 1" in prompt_lower:
            quantity = 1

        return ProductRequest(
            product_name="Samsung Galaxy S24",
            quantity=quantity,
        )


class FakeLLM:
    def invoke(self, prompt):
        response = MagicMock()

        prompt_lower = prompt.lower()

        # Intent classification
        if "intent" in prompt_lower:
            if "buy 2" in prompt_lower or "buy 1" in prompt_lower:
                response.content = "create_order"
            elif "is it available" in prompt_lower:
                response.content = "availability_check"
            elif "how much" in prompt_lower:
                response.content = "product_question"
            else:
                response.content = "unknown"

            return response

        # Final response generation
        if "order" in prompt_lower and "authoritative backend tool result" in prompt_lower:
            response.content = (
                "Your order has been successfully placed."
            )
        else:
            response.content = (
                "The Samsung Galaxy S24 is currently priced at $699.99."
            )

        return response

    def with_structured_output(self, schema):
        return FakeStructuredLLM()


@pytest.fixture
def mock_llm(monkeypatch):
    fake_llm = FakeLLM()

    monkeypatch.setattr(
        "app.agent.nodes.get_llm",
        lambda: fake_llm,
    )

    return fake_llm