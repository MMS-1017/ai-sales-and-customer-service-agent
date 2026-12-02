import logging

from app.agent.nodes.common import get_node_embedding_service, message_text
from app.config import Config, get_config
from app.rag import ChromaVectorStore, KnowledgeRetriever

logger = logging.getLogger(__name__)

RETRIEVAL_INTENTS = frozenset({
    "product_question",
    "recommendation",
    "policy_question",
    "general_customer_service",
})


def retrieve_context(state):
    """Retrieve relevant knowledge-base snippets for eligible intents."""
    if state.get("error"):
        return {"retrieved_context": []}

    intent = state.get("intent", "")
    messages = state.get("messages", [])

    if not messages or intent not in RETRIEVAL_INTENTS:
        return {"retrieved_context": []}

    try:
        embedding_service = get_node_embedding_service(
            get_config("EMBEDDING_MODEL", Config.EMBEDDING_MODEL)
        )
        vector_store = ChromaVectorStore(get_config("CHROMA_PATH", Config.CHROMA_PATH))
        retriever = KnowledgeRetriever(embedding_service, vector_store)
        results = retriever.retrieve(message_text(messages[-1]), top_k=3)
        return {"retrieved_context": results}
    except Exception as exc:
        logger.warning("RAG retrieval failed gracefully: %s", exc)
        return {"retrieved_context": []}
