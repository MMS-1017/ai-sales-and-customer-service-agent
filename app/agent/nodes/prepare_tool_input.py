def prepare_tool_input(state):
    """Validate and assemble structured arguments for the selected backend tool."""
    tool_name = state.get("tool_name")
    product_id = state.get("product_id")
    quantity = state.get("quantity")
    customer_id = state.get("customer_id")
    category = state.get("category")

    if tool_name == "get_best_sellers":
        return {
            "tool_input": {
                "category": category,
                "limit": 5,
            }
        }

    if not product_id:
        return {
            "tool_input": {},
            "error": "Product could not be identified.",
        }

    if tool_name == "get_product_details":
        return {
            "tool_input": {
                "product_id": product_id,
            }
        }

    if tool_name == "check_product_availability":
        return {
            "tool_input": {
                "product_id": product_id,
                "quantity": quantity or 1,
            }
        }

    if tool_name == "create_order":
        if not quantity:
            return {
                "tool_input": {},
                "error": "Please specify the quantity.",
            }

        if not customer_id:
            return {
                "tool_input": {},
                "error": "Customer identification is missing. Please provide your customer details.",
            }

        return {
            "tool_input": {
                "customer_id": customer_id,
                "product_id": product_id,
                "quantity": quantity,
            }
        }

    return {"tool_input": {}}
