def agent_decision(state):
    """Map the classified intent to the backend tool to execute, if any."""
    intent = state.get("intent")

    if intent == "product_comparison":
        return {"tool_name": None}
    if intent == "availability_check":
        tool_name = "check_product_availability"
    elif intent == "create_order":
        tool_name = "create_order"
    elif intent in {"product_question", "product_search"}:
        tool_name = "get_product_details"
    elif intent == "recommendation":
        tool_name = "get_best_sellers"
    else:
        tool_name = None

    return {"tool_name": tool_name}
