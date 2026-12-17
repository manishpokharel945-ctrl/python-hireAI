from datetime import datetime
from typing import Any

from pydantic import BaseModel


class MetricMetadata(BaseModel):
    source: str
    source_label: str
    freshness: datetime | None = None
    definition: str | None = None


class AnalyticsResponse(BaseModel):
    data: dict[str, Any]
    metadata: MetricMetadata
