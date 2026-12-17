"""Business Pydantic schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

# --- Business Category list (configurable, not hardcoded logic) ---
BUSINESS_CATEGORIES = [
    "clothing_fashion",
    "restaurant_cafe",
    "retail_shop",
    "electronics",
    "educational_institute",
    "consultancy",
    "ecommerce",
    "hotel_travel",
    "service_provider",
    "digital_marketing",
    "other",
]


class CreateBusinessRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    category: str | None = None
    description: str | None = Field(None, max_length=2000)
    country: str = Field(default="NP", max_length=10)
    timezone: str = Field(default="Asia/Kathmandu", max_length=50)
    currency: str = Field(default="NPR", max_length=10)
    phone: str | None = Field(None, max_length=30)
    email: str | None = Field(None, max_length=255)
    address: str | None = None
    website: str | None = Field(None, max_length=500)


class UpdateBusinessRequest(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    category: str | None = None
    description: str | None = Field(None, max_length=2000)
    country: str | None = Field(None, max_length=10)
    timezone: str | None = Field(None, max_length=50)
    currency: str | None = Field(None, max_length=10)
    phone: str | None = Field(None, max_length=30)
    email: str | None = Field(None, max_length=255)
    address: str | None = None
    website: str | None = Field(None, max_length=500)
    business_hours: dict | None = None


class BusinessResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    category: str | None
    description: str | None
    country: str
    timezone: str
    currency: str
    phone: str | None
    email: str | None
    address: str | None
    website: str | None
    logo_url: str | None
    business_hours: dict | None
    status: str
    onboarding_completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MembershipSummary(BaseModel):
    id: UUID
    business_id: UUID
    user_id: UUID
    role: str
    status: str
    permissions: list[str]
    custom_permissions: dict | None = None


class BusinessSwitchResponse(BaseModel):
    business: BusinessResponse
    membership: MembershipSummary


class BusinessListResponse(BaseModel):
    items: list[BusinessResponse]
    total: int


class BusinessCategoriesResponse(BaseModel):
    categories: list[str]
