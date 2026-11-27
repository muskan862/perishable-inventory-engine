from datetime import UTC, datetime

from pydantic import BaseModel, Field


class BatchCreate(BaseModel):
    batch_id: str = Field(..., min_length=1, max_length=64)
    crop: str = Field(..., min_length=1, max_length=32)
    quantity_kg: float = Field(..., gt=0)
    received_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    current_temp_c: float = Field(default=4.0)


class TelemetryUpdate(BaseModel):
    batch_id: str
    temp_c: float
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class OrderRequest(BaseModel):
    order_id: str
    crop: str
    requested_kg: float = Field(..., gt=0)


class BatchState(BaseModel):
    batch_id: str
    crop: str
    quantity_kg: float
    current_temp_c: float
    elapsed_days: float
    effective_shelf_life_days: float
    remaining_shelf_life_days: float
    spoilage_risk: str
    is_expired: bool


class AllocationItem(BaseModel):
    batch_id: str
    allocated_kg: float
    remaining_shelf_life_days: float


class OrderResult(BaseModel):
    order_id: str
    crop: str
    requested_kg: float
    fulfilled_kg: float
    shortfall_kg: float
    allocations: list[AllocationItem]
    stock_out_alert: bool
    ops_advisory: str