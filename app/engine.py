from datetime import UTC, datetime

from app.config import get_crop_rule
from app.models import AllocationItem, BatchCreate, BatchState, OrderResult


class InventoryEngine:
    def __init__(self) -> None:
        self.batches: dict[str, BatchCreate] = {}

    def add_or_update_batch(self, batch: BatchCreate) -> BatchState:
        self.batches[batch.batch_id] = batch
        return self.evaluate_batch(batch.batch_id)

    def update_temperature(self, batch_id: str, temp_c: float, recorded_at: datetime | None = None) -> BatchState:
        batch = self.batches[batch_id]
        batch.current_temp_c = temp_c
        if recorded_at is not None:
            batch.received_at = min(batch.received_at, recorded_at)
        return self.evaluate_batch(batch_id)

    def evaluate_batch(self, batch_id: str, now: datetime | None = None) -> BatchState:
        batch = self.batches[batch_id]
        current_time = now or datetime.now(UTC)
        if batch.received_at.tzinfo is None:
            received = batch.received_at.replace(tzinfo=UTC)
        else:
            received = batch.received_at.astimezone(UTC)

        elapsed_days = max(0.0, (current_time - received).total_seconds() / 86400.0)
        rule = get_crop_rule(batch.crop)

        excess_temp = max(0.0, batch.current_temp_c - rule["optimal_temp_c"])
        decay_factor = 1.0 + (excess_temp * rule["temp_penalty_per_c_per_day"])
        effective_life = max(0.1, rule["base_shelf_life_days"] / decay_factor)
        remaining_life = round(effective_life - elapsed_days, 2)
        is_expired = remaining_life <= 0 or batch.quantity_kg <= 0

        if is_expired:
            risk = "EXPIRED_OR_EMPTY"
        elif remaining_life <= 1.0 or excess_temp >= 8.0:
            risk = "HIGH"
        elif remaining_life <= rule["safety_stock_days"] or excess_temp >= 4.0:
            risk = "MEDIUM"
        else:
            risk = "LOW"

        return BatchState(
            batch_id=batch.batch_id,
            crop=batch.crop.lower(),
            quantity_kg=round(max(0.0, batch.quantity_kg), 2),
            current_temp_c=batch.current_temp_c,
            elapsed_days=round(elapsed_days, 3),
            effective_shelf_life_days=round(effective_life, 2),
            remaining_shelf_life_days=remaining_life,
            spoilage_risk=risk,
            is_expired=is_expired,
        )

    def list_active_batches(self, crop: str | None = None) -> list[BatchState]:
        states: list[BatchState] = []
        for batch_id, batch in self.batches.items():
            if crop and batch.crop.lower() != crop.lower().strip():
                continue
            state = self.evaluate_batch(batch_id)
            if not state.is_expired and state.quantity_kg > 0:
                states.append(state)
        return sorted(states, key=lambda s: s.remaining_shelf_life_days)

    def fulfill_order_fefo(self, order_id: str, crop: str, requested_kg: float) -> OrderResult:
        rule = get_crop_rule(crop)
        eligible = self.list_active_batches(crop=crop)
        remaining_needed = requested_kg
        fulfilled = 0.0
        allocations: list[AllocationItem] = []

        for state in eligible:
            if remaining_needed <= 0:
                break
            take = min(state.quantity_kg, remaining_needed)
            self.batches[state.batch_id].quantity_kg = round(state.quantity_kg - take, 2)
            fulfilled = round(fulfilled + take, 2)
            remaining_needed = round(remaining_needed - take, 2)
            allocations.append(
                AllocationItem(
                    batch_id=state.batch_id,
                    allocated_kg=round(take, 2),
                    remaining_shelf_life_days=state.remaining_shelf_life_days,
                )
            )

        post_order_usable_kg = sum(s.quantity_kg for s in self.list_active_batches(crop=crop))
        safety_threshold_kg = rule["daily_demand"] * rule["safety_stock_days"]
        shortfall = round(max(0.0, requested_kg - fulfilled), 2)
        stock_out_alert = shortfall > 0 or post_order_usable_kg < safety_threshold_kg

        if shortfall > 0 and len(allocations) == 0:
            advisory = (
                f"CRITICAL: No usable {crop} stock available (possible heat spoilage or depletion). "
                f"Trigger emergency mandi procurement for at least {shortfall} kg."
            )
        elif stock_out_alert:
            advisory = (
                f"WARNING: Usable {crop} stock ({round(post_order_usable_kg, 1)} kg) is below safety buffer "
                f"({round(safety_threshold_kg, 1)} kg). Dispatch replenishment batch soon."
            )
        else:
            advisory = f"HEALTHY: Fulfilled via FEFO with {round(post_order_usable_kg, 1)} kg safe stock remaining."

        return OrderResult(
            order_id=order_id,
            crop=crop.lower(),
            requested_kg=requested_kg,
            fulfilled_kg=fulfilled,
            shortfall_kg=shortfall,
            allocations=allocations,
            stock_out_alert=stock_out_alert,
            ops_advisory=advisory,
        )