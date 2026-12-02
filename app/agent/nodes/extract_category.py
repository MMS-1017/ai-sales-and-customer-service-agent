import logging
from textwrap import dedent

from pydantic import BaseModel, Field

from app.agent.nodes.common import format_conversation_history, get_node_llm

logger = logging.getLogger(__name__)


class CategoryRequest(BaseModel):
    """Structured extraction schema for a requested product category."""

    category: str | None = Field(
        default=None,
        description=(
            "The product category mentioned by the customer "
            "(e.g. 'headphones', 'laptops', 'smartphones'). "
            "Return null if no specific category is mentioned."
        ),
    )


def extract_category(state):
    """Extract a generic product category filter for recommendations."""
    messages = state.get("messages", [])
    conversation_history = format_conversation_history(messages)

    prompt = dedent(f"""
        Extract the product category from the customer's request.

        Rules:
        - Return only a generic category keyword such as 'headphones',
          'laptops', 'smartphones', 'tablets', 'cameras', etc.
        - Do NOT return a brand or model name.
        - Return null if no specific category is mentioned
          (the customer is asking for best sellers in general).

        Conversation:
        {conversation_history}
    """).strip()

    try:
        result = get_node_llm().with_structured_output(CategoryRequest).invoke(prompt)
        logger.debug("Category extraction result: %s", result.category)
        return {"category": result.category}
    except Exception:
        logger.exception("Category extraction LLM call failed")
        return {"category": None}
