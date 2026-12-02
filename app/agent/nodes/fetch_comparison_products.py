from app.services import ProductService


def fetch_comparison_products(state):
    """Resolve extracted names against active DB products and return authoritative facts."""
    if state.get("error"):
        return {}

    names = state.get("comparison_product_names") or []
    if len(names) < 2:
        return {"error": "I couldn't identify the products to compare. Please send their names again."}

    resolved = []
    used_ids = set()
    for name in names[:5]:
        match_result = ProductService.match_product(query=name)
        product = match_result.get("product") if match_result.get("success") else None

        if product is None or product.id in used_ids:
            return {
                "error": (
                    f"I couldn't confidently match '{name}' to a unique product "
                    "in the catalog. Please confirm the product names."
                )
            }

        used_ids.add(product.id)
        resolved.append({
            "product_id": product.id,
            "product_name": product.name,
            "description": product.description,
            "category": product.category,
            "price": f"${product.price:.2f}",
            "is_available": product.stock_quantity > 0,
        })

    if len(resolved) < 2:
        return {"error": "Please mention at least two products that you want to compare."}

    return {"comparison_products": resolved}
