import logging
import re
from textwrap import dedent

from pydantic import BaseModel, Field

from app.agent.nodes.common import format_conversation_history, get_node_llm

logger = logging.getLogger(__name__)


class ProductComparisonRequest(BaseModel):
    """Structured extraction schema for product names being compared."""

    product_names: list[str] = Field(
        default_factory=list,
        description=(
            "Names of the two or more distinct products explicitly present in the "
            "conversation and being compared. Do not invent or add products."
        ),
    )


def extract_comparison_products(state):
    """Extract only products already mentioned in the conversation."""
    messages = state.get("messages", [])
    conversation = format_conversation_history(messages)
    prompt = dedent(f"""
        The customer is asking to compare products mentioned earlier.
        Extract the names of the distinct products that are actually present in the
        conversation, especially product names in the Agent's most recent product list.

        Rules:
        - Return at least two products only when at least two are explicitly present.
        - Copy product names as accurately as possible from the conversation.
        - Do not invent, infer, or add products.
        - Do not return generic category names.
        - If fewer than two products can be identified, return an empty list.

        Conversation:
        {conversation}
    """).strip()

    try:
        result = get_node_llm().with_structured_output(ProductComparisonRequest).invoke(prompt)
    except Exception:
        logger.exception("Comparison product extraction LLM call failed")
        return {"error": "I couldn't process that comparison request right now. Please try again."}

    names = []
    seen = set()
    for name in result.product_names:
        cleaned = name.strip()
        key = re.sub(r"[^a-z0-9]+", "", cleaned.lower())
        if cleaned and key and key not in seen:
            names.append(cleaned)
            seen.add(key)
    return {"comparison_product_names": names}
