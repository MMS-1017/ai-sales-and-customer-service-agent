from pydantic import BaseModel, Field


class ProductDetailsInput(BaseModel):
    """Input schema for retrieving product details."""

    product_id: int


class AvailabilityInput(BaseModel):
    """Input schema for checking product stock availability."""

    product_id: int
    quantity: int = Field(default=1, gt=0)


class CreateOrderInput(BaseModel):
    """Input schema for creating a customer order."""

    customer_id: int
    product_id: int
    quantity: int = Field(gt=0)


class BestSellersInput(BaseModel):
    """Input schema for retrieving best-selling products."""

    category: str | None = Field(
                                default=None,
                                description="Optional product category to filter by"
                            )

    limit: int = Field(
                        default=5,
                        gt=0,
                        le=20,
                        description="Maximum number of results to return.",
                    )