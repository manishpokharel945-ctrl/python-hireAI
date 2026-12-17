"""Model package — import all models so Alembic sees them."""

from app.models.user import User, RefreshToken  # noqa: F401
from app.models.business import Business, BusinessMember  # noqa: F401
from app.models.domain import (  # noqa: F401
    SocialAccount,
    Customer,
    Conversation,
    Message,
    AIRun,
    AISetting,
    AutomationRule,
    KnowledgeDocument,
    KnowledgeChunk,
    ContentPost,
    ScheduledPost,
    Product,
    Lead,
    SubscriptionPlan,
    Subscription,
    Invoice,
    OnboardingProgress,
    UsageRecord,
    CustomerNote,
    AccountInsightsDaily,
    PostInsights,
    AnalyticsDaily,
    AuditLog,
    WebhookEvent,
    DataDeletionRequest,
    BusinessPolicy,
    PlatformAlert,
)
