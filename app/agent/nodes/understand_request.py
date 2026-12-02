import logging

from app.agent.nodes.common import format_conversation_history, get_node_llm, message_text
from app.agent.prompts import INTENT_PROMPT

logger = logging.getLogger(__name__)

ALLOWED_INTENTS = frozenset({
    "product_search",
    "product_question",
    "product_comparison",
    "recommendation",
    "policy_question",
    "availability_check",
    "create_order",
    "general_customer_service",
    "unknown",
})


def understand_request(state):
    """Classify the latest customer message into a supported agent intent."""
    messages = state.get("messages", [])
    if not messages:
        return {"intent": "unknown"}

    conversation_history = format_conversation_history(messages[:-1])
    latest_message = message_text(messages[-1])

    prompt = INTENT_PROMPT.format(
        conversation_history=conversation_history,
        message=latest_message,
    )

    try:
        result = get_node_llm().invoke(prompt)
        intent = (result.content or "").strip().lower()
    except Exception:
        logger.exception("Intent classification LLM call failed")
        return {
            "intent": "unknown",
            "error": "I'm temporarily unable to process your request. Please try again shortly.",
        }

    if intent not in ALLOWED_INTENTS:
        intent = "unknown"

    return {"intent": intent}
