from datetime import datetime, timezone

from app.extensions import db


class Customer(db.Model):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    
    name = db.Column(db.String(120), nullable=False)
    
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    orders = db.relationship(
        "Order",
        back_populates="customer",
        cascade="all, delete-orphan",
    )

    channel_identities = db.relationship(
        "CustomerChannelIdentity",
        back_populates="customer",
        cascade="all, delete-orphan",
    )

    conversations = db.relationship(
        "Conversation",
        back_populates="customer",
        cascade="all, delete-orphan",
    )
    
    # Object Representation when printing or debugging
    def __repr__(self):
        return f"<Customer {self.email}>"