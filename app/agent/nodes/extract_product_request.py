import logging
from textwrap import dedent

from pydantic import BaseModel, Field

from app.agent.nodes.common import format_conversation_history, get_node_llm

logger = logging.getLogger(__name__)


class ProductRequest(BaseModel):
    """Structured extraction schema for a customer product request."""

    product_name: str | None = Field(
        default=None,
        description="The product name mentioned by the customer.",
    )
    quantity: int | None = Field(
        default=None,
        gt=0,
        description="The requested quantity.",
    )


def extract_product_request(state):
    """Extract the target product name and optional quantity from conversation history."""
    messages = state.get("messages", [])
    conversation_history = format_conversation_history(messages)

    prompt = dedent(f"""
        Extract the product request from the conversation.

        Rules:
        - Use the conversation history to resolve references such as:
          "it", "this product", "that phone".
        - Only extract product information that exists in the conversation.
        - Do not invent storage, color, network type, variants, or specifications.
        - If the product is already mentioned earlier, reuse it.
        - Quantity should only be extracted when explicitly stated.
        - Return null when a value cannot be determined.

        Conversation:
        {conversation_history}
    """).strip()

    try:
        request = get_node_llm().with_structured_output(ProductRequest).invoke(prompt)
    except Exception:
        logger.exception("Product request extraction LLM call failed")
        return {"error": "I couldn't process your product request right now. Please try again."}

    logger.debug(
        "Extracted product request: product_name=%r quantity=%r",
        request.product_name,
        request.quantity,
    )

    return {
        "product_name": request.product_name,
        "quantity": request.quantity,
    }
