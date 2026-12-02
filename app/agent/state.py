from typing import TypedDict

class AgentState(TypedDict, total=False): # All keys are optional

    messages: list
    intent: str
    customer_id: int | None
    customer_profile: dict | None
    cross_channel_context: list[str] | None

    retrieved_context: list

    product_name: str | None
    category: str | None
    quantity: int | None
    product_id: int | None
    comparison_product_names: list[str] | None
    comparison_products: list[dict] | None

    tool_name: str | None
    tool_input: dict | None
    tool_result: dict | None

    response: str | None
    error: str | None