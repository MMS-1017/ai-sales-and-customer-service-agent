import re

from rapidfuzz import fuzz
from sqlalchemy import func

from app.extensions import db
from app.models import OrderItem, Product

ACCESSORY_KEYWORDS = {
    "case", "cases", "cover", "covers", "charger", "chargers", "charging",
    "cable", "cables", "cord", "cords", "protector", "protectors",
    "strap", "straps", "band", "bands", "skin", "skins", "pouch", "pouches",
    "sleeve", "sleeves", "stand", "stands", "mount", "mounts", "dock", "docks",
    "adapter", "adapters", "replacement", "tip", "tips", "eartip", "eartips",
    "holder", "holders",
}

VARIANT_KEYWORDS = {
    "nc", "anc", "pro", "max", "ultra", "plus", "mini", "lite", "se", "fe",
    "prime", "air", "play", "sport", "active", "cellular", "wifi", "lte", "5g",
    "edition", "duo", "zoom", "edge",
}

CATEGORY_SYNONYMS = {
    "phone": {"smartphones", "smartphone", "phones", "mobile", "mobiles", "cellphone"},
    "phones": {"smartphones", "smartphone", "phone", "mobile", "mobiles"},
    "smartphone": {"smartphones", "smartphone", "phone", "phones", "mobile", "mobiles"},
    "smartphones": {"smartphones", "smartphone", "phone", "phones", "mobile", "mobiles"},
    "mobile": {"smartphones", "smartphone", "phone", "phones", "mobile", "mobiles"},
    "earbuds": {"earbuds", "earbud", "earphones", "earphone", "headphones", "headphone", "audio"},
    "earbud": {"earbuds", "earbud", "earphones", "earphone", "headphones", "headphone", "audio"},
    "earphones": {"earbuds", "earbud", "earphones", "earphone", "headphones", "headphone", "audio"},
    "headphones": {"earbuds", "earbud", "earphones", "earphone", "headphones", "headphone", "audio", "headset"},
    "headset": {"earbuds", "earbud", "earphones", "earphone", "headphones", "headphone", "audio", "headset"},
    "laptop": {"laptops", "laptop", "notebook", "notebooks", "computer", "computers", "pc"},
    "laptops": {"laptops", "laptop", "notebook", "notebooks", "computer", "computers", "pc"},
}

COMMON_FILLERS = {
    "the", "a", "an", "and", "or", "for", "with", "in", "on", "at", "to", "by",
    "of", "buy", "get", "want", "need", "purchase", "order", "price", "cost",
    "please", "can", "i", "me", "new", "original", "device", "item", "product",
    "black", "white", "silver", "gray", "grey", "blue", "red", "gold",
}


def normalize_product_name(text: str | None) -> str:
    """Normalize text for consistent product matching."""
    if not text:
        return ""
    cleaned = text.lower().strip()
    cleaned = re.sub(r"[^\w\s]|_", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def compact_key(text: str | None) -> str:
    """Extract a compact alphanumeric key for format-tolerant equality (e.g. 'r-50i' vs 'r50i')."""
    if not text:
        return ""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def tokenize_name(text: str | None) -> list[str]:
    """Split normalized text into word/identifier tokens."""
    norm = normalize_product_name(text)
    return norm.split() if norm else []

# The following two functions to organize the shape of the result:
def _match_failure(error: str, *, candidates=None, match_type: str = "none", is_ambiguous: bool = False) -> dict:
    return {
        "success": False,
        "product": None,
        "product_id": None,
        "candidates": candidates or [],
        "match_type": match_type,
        "is_ambiguous": is_ambiguous,
        "error": error,
    }


def _match_success(product: Product, match_type: str) -> dict:
    return {
        "success": True,
        "product": product,
        "product_id": product.id,
        "candidates": [product],
        "match_type": match_type,
        "is_ambiguous": False,
        "error": None,
    }


class ProductService:

    @staticmethod
    def get_product(product_id: int):
        return Product.query.filter_by(id=product_id, is_active=True).first()

    @staticmethod
    def search_products(query: str | None = None, category: str | None = None):
        products_query = Product.query.filter_by(is_active=True)

        if query:
            search_pattern = f"%{query}%"
            products_query = products_query.filter(
                db.or_(
                    Product.name.ilike(search_pattern),
                    Product.description.ilike(search_pattern),
                )
            )

        if category:
            products_query = products_query.filter(Product.category.ilike(category))

        return products_query.order_by(Product.name).all()

    @staticmethod
    def _exact_matches(products: list[Product], norm_query: str, comp_query: str) -> list[Product]:
        exact = [p for p in products if normalize_product_name(p.name) == norm_query]
        if not exact and comp_query:
            exact = [p for p in products if compact_key(p.name) == comp_query]
        return exact

    @staticmethod
    def _alias_matches(products: list[Product], norm_query: str, comp_query: str) -> list[Product]:
        """Searches for alternative names reserved for the product."""
        matches: list[Product] = []
        for p in products:
            aliases = getattr(p, "aliases", None)
            if not aliases:
                continue
            if isinstance(aliases, str):
                alias_list = [a.strip() for a in aliases.split(",") if a.strip()]
            elif isinstance(aliases, (list, tuple, set)):
                alias_list = [str(a).strip() for a in aliases if str(a).strip()]
            else:
                alias_list = []

            for alias in alias_list:
                if normalize_product_name(alias) == norm_query or (comp_query and compact_key(alias) == comp_query):
                    matches.append(p)
                    break
        return matches

    @staticmethod
    def _score_partial_candidate(product: Product, norm_query: str, query_tokens: set[str],
                                query_accessories: set[str], query_variants: set[str]) -> float:
        p_norm = normalize_product_name(product.name)
        p_name_tokens = set(tokenize_name(product.name))
        p_cat_tokens = set(tokenize_name(getattr(product, "category", "") or ""))
        p_desc_tokens = set(tokenize_name((getattr(product, "description", "") or "")[:300]))

        # Accessory Guard: explicit accessory query must match an accessory product
        if query_accessories and not any(
            acc in p_name_tokens or acc in p_cat_tokens for acc in query_accessories
        ):
            return None

        # Variant Guard: explicit variant modifier must appear in candidate name
        if query_variants:
            if any(not any(fuzz.ratio(v, pt) >= 80 for pt in p_name_tokens) for v in query_variants):
                return None

        candidate_variants = {pt for pt in p_name_tokens if pt in VARIANT_KEYWORDS}
        unrequested_variants = candidate_variants - query_variants

        # Token Coverage Check across name, category/synonyms, and description
        for qt in query_tokens:
            if qt in COMMON_FILLERS or qt in query_accessories:
                continue
            if any(fuzz.ratio(qt, pt) >= 75 for pt in p_name_tokens):
                continue
            if any(fuzz.ratio(qt, pt) >= 75 for pt in p_cat_tokens):
                continue
            if any(syn in p_cat_tokens for syn in CATEGORY_SYNONYMS.get(qt, set())):
                continue
            if any(fuzz.ratio(qt, pt) >= 80 for pt in p_desc_tokens):
                continue
            return None

        ts_score = fuzz.token_sort_ratio(norm_query, p_norm)
        tset_score = fuzz.token_set_ratio(norm_query, p_norm)

        p_base_tokens = p_name_tokens - candidate_variants
        base_tokens_in_query = sum(
            1 for pt in p_base_tokens
            if any(fuzz.ratio(pt, qt) >= 80 for qt in query_tokens)
        )
        base_coverage = base_tokens_in_query / max(len(p_base_tokens), 1)

        name_tokens_in_query = sum(
            1 for pt in p_name_tokens
            if any(fuzz.ratio(pt, qt) >= 80 for qt in query_tokens)
        )
        name_coverage = name_tokens_in_query / max(len(p_name_tokens), 1)

        is_subset = query_tokens.issubset(p_name_tokens)
        if is_subset and len(query_tokens) < len(p_name_tokens):
            len_ratio = len(norm_query) / max(len(p_norm), 1)
            score = 75.0 + 15.0 * len_ratio + (5.0 if p_norm.startswith(norm_query) else 0.0)
        else:
            score = 0.5 * ts_score + 0.5 * tset_score
            if name_coverage >= 1.0:
                score = max(score, 85.0)

        if unrequested_variants and base_coverage >= 0.8:
            score -= 15.0 * len(unrequested_variants)

        if not is_subset and p_norm.startswith(norm_query):
            score += 5.0

        return score if score >= 60.0 else None

    @classmethod
    def match_product(cls, query: str | None, active_only: bool = True) -> dict:
        """Deterministic 5-stage product matching pipeline."""
        if not query or not query.strip():
            return _match_failure("Product name could not be identified.")

        raw_query = query.strip()
        norm_query = normalize_product_name(raw_query)
        comp_query = compact_key(raw_query)
        query_tokens = set(tokenize_name(raw_query))

        products = (
            cls.list_active_products()
            if active_only
            else Product.query.order_by(Product.name).all()
        )
        if not products:
            return _match_failure(f"Product '{raw_query}' was not found.")

        exact_matches = cls._exact_matches(products, norm_query, comp_query)
        if len(exact_matches) == 1:
            return _match_success(exact_matches[0], "exact")
        if len(exact_matches) > 1:
            options = ", ".join(f"{p.name} (ID: {p.id})" for p in exact_matches[:3])
            return _match_failure(
                f"Multiple products matched '{raw_query}': {options}. Please specify which one you mean.",
                candidates=exact_matches,
                match_type="exact",
                is_ambiguous=True,
            )

        alias_matches = cls._alias_matches(products, norm_query, comp_query)
        if len(alias_matches) == 1:
            return _match_success(alias_matches[0], "alias")
        if len(alias_matches) > 1:
            options = ", ".join(p.name for p in alias_matches[:3])
            return _match_failure(
                f"Multiple products matched '{raw_query}': {options}. Please clarify which one you mean.",
                candidates=alias_matches,
                match_type="alias",
                is_ambiguous=True,
            )

        query_accessories = {qt for qt in query_tokens if qt in ACCESSORY_KEYWORDS}
        query_variants = {qt for qt in query_tokens if qt in VARIANT_KEYWORDS}

        scored_candidates: list[tuple[Product, float]] = []
        for product in products:
            score = cls._score_partial_candidate(
                product, norm_query, query_tokens, query_accessories, query_variants
            )
            if score is not None:
                scored_candidates.append((product, score))

        if not scored_candidates:
            return _match_failure(f"Product '{raw_query}' was not found.")

        scored_candidates.sort(key=lambda item: item[1], reverse=True)
        best_prod, best_score = scored_candidates[0]
        second_score = scored_candidates[1][1] if len(scored_candidates) > 1 else 0

        if len(scored_candidates) == 1 or (best_score >= 80 and (best_score - second_score) >= 12):
            return _match_success(best_prod, "partial")

        top_candidates = [p for p, sc in scored_candidates if sc >= (best_score - 10)][:4]
        options = ", ".join(p.name for p in top_candidates)
        return _match_failure(
            f"Did you mean one of these? {options}",
            candidates=top_candidates,
            match_type="partial",
            is_ambiguous=True,
        )

    @staticmethod
    def check_availability(product_id: int, quantity: int):
        product = ProductService.get_product(product_id)

        if not product:
            return {"success": False, "error": "Product not found."}

        if quantity <= 0:
            return {"success": False, "error": "Quantity must be greater than zero."}

        return {
            "success": True,
            "product_id": product.id,
            "product_name": product.name,
            "requested_quantity": quantity,
            "available_quantity": product.stock_quantity,
            "in_stock": product.stock_quantity >= quantity,
        }

    @staticmethod
    def list_active_products():
        return Product.query.filter_by(is_active=True).order_by(Product.name).all()

    @staticmethod
    def get_best_sellers(category: str | None = None, limit: int = 5):
        units_sold = func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold")

        query = (
            db.session.query(Product, units_sold)
            .outerjoin(OrderItem, OrderItem.product_id == Product.id)
            .filter(Product.is_active == True)
        )

        if category:
            cleaned = category.strip().lower()
            terms = {cleaned} | CATEGORY_SYNONYMS.get(cleaned, set())
            query = query.filter(db.or_(*(Product.category.ilike(f"%{term}%") for term in sorted(terms))))

        return (
            query
            .group_by(Product.id)
            .order_by(db.desc("units_sold"), Product.name)
            .limit(limit)
            .all()
        )
