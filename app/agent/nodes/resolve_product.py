import logging

from app.services import ProductService

logger = logging.getLogger(__name__)


def resolve_product(state):
    """Resolve an extracted product name to a unique catalog product ID."""
    if state.get("error"):
        return {}

    product_name = state.get("product_name")
    if not product_name:
        return {"error": "Product name could not be identified."}

    match_result = ProductService.match_product(query=product_name)
    logger.debug(
        "Product match result: query=%r match_type=%s product_id=%s is_ambiguous=%s",
        product_name,
        match_result.get("match_type"),
        match_result.get("product_id"),
        match_result.get("is_ambiguous"),
    )

    if match_result.get("success") and match_result.get("product_id"):
        return {"product_id": match_result["product_id"]}

    return {"error": match_result.get("error", f"Product '{product_name}' was not found.")}
