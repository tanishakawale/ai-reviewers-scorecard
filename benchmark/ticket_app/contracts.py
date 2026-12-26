from datetime import UTC, datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Credentials(StrictInput):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        value = value.strip().lower()
        local, sep, domain = value.partition("@")
        if not sep or not local or "." not in domain or "@" in domain or any(c.isspace() for c in value):
            raise ValueError("Invalid email")
        return value

class EventCreate(StrictInput):
    title: str = Field(min_length=1, max_length=120)
    starts_at: datetime
    price_paise: int = Field(gt=0, le=100_000_000, strict=True)
    seat_count: int = Field(gt=0, le=100, strict=True)

    @field_validator("starts_at")
    @classmethod
    def future_event(cls, value):
        if value.tzinfo is None or value <= datetime.now(UTC):
            raise ValueError("Event must start in the future with a timezone")
        return value

class BookingCreate(StrictInput):
    seat_id: UUID

class PaymentCreate(StrictInput):
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")

class RefundCreate(PaymentCreate):
    amount_paise: int = Field(gt=0, le=100_000_000, strict=True)
