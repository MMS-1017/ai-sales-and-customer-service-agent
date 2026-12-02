from datetime import datetime, timezone
from app.extensions import db
from sqlalchemy import CheckConstraint


class Product(db.Model):
    __tablename__ = "products"

    __table_args__ = (
            CheckConstraint(
                "stock_quantity >= 0",
                name="check_product_stock_nonnegative",
            ),
        )

    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(db.String(200), nullable=False, index=True)

    description = db.Column(db.Text, nullable=False)

    price = db.Column(db.Numeric(10, 2), nullable=False)

    category = db.Column(db.String(100), nullable=False, index=True)

    stock_quantity = db.Column(db.Integer, nullable=False, default=0)

    is_active = db.Column(db.Boolean, nullable=False, default=True,  index=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    order_items = db.relationship(
        "OrderItem",
        back_populates="product",
    )

    def __repr__(self):
        return f"<Product {self.name}>"
