import logging

from app.config import Config, get_config
from app.extensions import db
from app.models import KnowledgeDocument
from app.rag.embeddings import get_embedding_service
from app.rag.ingestion import KnowledgeIngestionService
from app.rag.vectorstore import ChromaVectorStore

logger = logging.getLogger(__name__)


class KnowledgeService:

    @staticmethod
    def _get_ingestion_service():
        embedding_service = get_embedding_service(
            get_config("EMBEDDING_MODEL", Config.EMBEDDING_MODEL)
        )
        vector_store = ChromaVectorStore(
            path=get_config("CHROMA_PATH", Config.CHROMA_PATH)
        )
        return KnowledgeIngestionService(
            embedding_service=embedding_service,
            vector_store=vector_store,
        )

    @staticmethod
    def _validate_document_fields(
        title: str,
        content: str,
        category: str,
        source: str | None = None,
    ) -> tuple[dict | None, str | None]:
        cleaned_title = (title or "").strip()
        cleaned_content = (content or "").strip()
        cleaned_category = (category or "").strip()
        cleaned_source = source.strip() if source and source.strip() else None

        if not cleaned_title:
            return None, "Title is required."
        if not cleaned_content:
            return None, "Content is required."

        return {
            "title": cleaned_title,
            "content": cleaned_content,
            "category": cleaned_category,
            "source": cleaned_source,
        }, None

    @staticmethod
    def list_documents():
        return (
            KnowledgeDocument.query
            .order_by(KnowledgeDocument.updated_at.desc())
            .all()
        )

    @staticmethod
    def get_document(document_id: int):
        return db.session.get(KnowledgeDocument, document_id)

    @staticmethod
    def create_document(title: str, content: str, category: str, source: str | None = None):
        fields, err = KnowledgeService._validate_document_fields(title, content, category, source)
        if err:
            return {"success": False, "error": err}

        try:
            document = KnowledgeDocument(**fields)
            db.session.add(document)
            db.session.flush()

            ingestion_service = KnowledgeService._get_ingestion_service()
            chunks = ingestion_service.ingest_document(document)

            db.session.commit()
            return {
                "success": True,
                "document_id": document.id,
                "chunks": chunks,
            }
        except Exception:
            db.session.rollback()
            logger.exception("Failed to create knowledge document")
            return {
                "success": False,
                "error": "Failed to create knowledge document.",
            }

    @staticmethod
    def update_document(
        document_id: int,
        title: str,
        content: str,
        category: str,
        source: str | None = None,
    ):
        document = KnowledgeService.get_document(document_id)
        if not document:
            return {"success": False, "error": "Knowledge document not found."}

        fields, err = KnowledgeService._validate_document_fields(title, content, category, source)
        if err:
            return {"success": False, "error": err}

        old_values = {
            "title": document.title,
            "content": document.content,
            "category": document.category,
            "source": document.source,
        }

        try:
            ingestion_service = KnowledgeService._get_ingestion_service()
            vector_store = ingestion_service.vector_store
            old_ids = vector_store.get_document_ids(document.id)

            document.title = fields["title"]
            document.content = fields["content"]
            document.category = fields["category"]
            document.source = fields["source"]

            chunks = ingestion_service.ingest_document(document)

            new_ids = {f"doc-{document.id}-chunk-{index}" for index in range(chunks)}
            obsolete_ids = [vector_id for vector_id in old_ids if vector_id not in new_ids]
            vector_store.delete_documents(obsolete_ids)

            db.session.commit()
            return {
                "success": True,
                "document_id": document.id,
                "chunks": chunks,
            }
        except Exception:
            db.session.rollback()
            logger.exception("Failed to update knowledge document id=%s", document_id)
            document.title = old_values["title"]
            document.content = old_values["content"]
            document.category = old_values["category"]
            document.source = old_values["source"]
            return {
                "success": False,
                "error": (
                    "Failed to update knowledge document. "
                    "The vector store may require a rebuild."
                ),
            }

    @staticmethod
    def delete_document(document_id: int):
        document = KnowledgeService.get_document(document_id)
        if not document:
            return {"success": False, "error": "Knowledge document not found."}

        try:
            db.session.delete(document)
            db.session.commit()
        except Exception:
            db.session.rollback()
            logger.exception("Failed to delete knowledge document id=%s from DB", document_id)
            return {
                "success": False,
                "error": "Failed to delete knowledge document.",
            }

        try:
            ingestion_service = KnowledgeService._get_ingestion_service()
            ingestion_service.vector_store.delete_document(document_id)
        except Exception:
            logger.warning(
                "Knowledge document id=%s deleted from DB, but vector cleanup failed",
                document_id,
                exc_info=True,
            )

        return {
            "success": True,
            "document_id": document_id,
        }