import logging
from textwrap import dedent

from app.agent.nodes.common import format_conversation_history, get_node_llm
from app.agent.prompts import SYSTEM_PROMPT
from app.schemas import sanitize_tool_result

logger = logging.getLogger(__name__)


def generate_response(state):
    """Generate the final customer-facing response from state, tools, and retrieved context."""
    messages = state.get("messages", [])
    tool_result = state.get("tool_result")
    retrieved_context = state.get("retrieved_context", [])
    error = state.get("error")

    # Never ask the LLM to recover from a failed backend operation.
    if error:
        return {"response": error}

    if isinstance(tool_result, dict) and not tool_result.get("success", True):
        tool_error = tool_result.get("error", "The requested operation could not be completed.")
        return {"response": f"I couldn't complete that request: {tool_error}"}

    comparison_products = state.get("comparison_products") or []
    if comparison_products:
        comparison_prompt = dedent(f"""
            {SYSTEM_PROMPT}

            The customer asked to compare products. Compare ONLY the products and facts
            in the authoritative database data below. Explain the practical differences
            using available descriptions, categories, prices, and availability status.
            Never reveal exact inventory counts or the stock_quantity field.
            If a product is in stock, say it is available to order; otherwise say it is
            currently unavailable.
            Do not invent technical specifications or features. If a useful specification
            is missing, explicitly say it is not available in the store data.
            Do not claim one is better unless the supplied data supports that conclusion.
            Answer in the same language as the customer's latest message.
            Keep the comparison clear and easy to read, preferably one short section per product
            followed by a concise recommendation only if supported by the data.

            AUTHORITATIVE PRODUCT DATA:
            {comparison_products}

            Conversation:
            {format_conversation_history(messages)}
        """).strip()
        try:
            response = get_node_llm().invoke(comparison_prompt)
            return {"response": response.content}
        except Exception:
            logger.exception("Comparison response generation LLM call failed")
            return {"response": "I'm temporarily unable to generate a comparison right now. Please try again shortly."}

    context_text = "\n\n".join(
        item["content"] for item in retrieved_context
        if item.get("content")
    )

    cross_channel_items = state.get("cross_channel_context") or []
    cross_channel_block = ""
    if cross_channel_items:
        joined = "\n".join(cross_channel_items)
        cross_channel_block = (
            "\nCross-channel customer context (reference only; verify current "
            "prices and availability via backend tools):\n"
            f"{joined}\n"
        )

    tool_text = ""
    if tool_result:
        sanitized_tool_result = sanitize_tool_result(tool_result)
        tool_text = dedent(f"""
            AUTHORITATIVE BACKEND TOOL RESULT:
            {sanitized_tool_result}

            IMPORTANT:
            - Treat this backend result as the source of truth for current product price,
              stock availability, and order information.
            - Preserve numeric values exactly. Do not round, approximate, convert, or
              replace them with values from conversation history or general knowledge.
            - For product descriptions, use only the description returned by the tool.
            - Do not add product specifications from model knowledge.
        """).strip()

    conversation_text = format_conversation_history(messages)

    prompt = dedent(f"""
        {SYSTEM_PROMPT}

        Retrieved knowledge:
        {context_text or "No relevant knowledge retrieved."}
        {cross_channel_block}
        {tool_text}

        Conversation:
        {conversation_text}

        Generate the final response to the customer.
    """).strip()

    try:
        response = get_node_llm().invoke(prompt)
        return {"response": response.content}
    except Exception:
        logger.exception("Final response generation LLM call failed")
        return {"response": "I'm temporarily unable to respond right now. Please try again shortly."}
