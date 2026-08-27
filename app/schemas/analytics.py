import uuid
from datetime import date

from app.schemas.common import ORMModel


class AnalyticsOverviewOut(ORMModel):
    total_snapshots: int
    date_range_start: date | None
    date_range_end: date | None
    aggregated_metrics: dict


class PublicationAnalyticsOut(ORMModel):
    content_id: uuid.UUID
    snapshot_date: date
    metrics: dict
