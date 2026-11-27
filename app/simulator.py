import random
from uuid import uuid4

from app.config import get_crop_rule
from app.engine import InventoryEngine
from app.models import BatchCreate, BatchState, OrderResult
from app.store import TelemetryStore


class ColdChainSimulator:
    def __init__(self, engine: InventoryEngine, store: TelemetryStore, seed: int = 42) -> None:
        self.engine = engine
        self.store = store
        self.rng = random.Random(seed)

    def seed_initial_batches(self) -> list[BatchState]:
        seeds = [
            BatchCreate(batch_id="B-TOM-1", crop="tomato", quantity_kg=180.0, current_temp_c=10.5),
            BatchCreate(batch_id="B-TOM-2", crop="tomato", quantity_kg=220.0, current_temp_c=9.8),
            BatchCreate(batch_id="B-MLK-1", crop="milk", quantity_kg=240.0, current_temp_c=4.2),
            BatchCreate(batch_id="B-BAN-1", crop="banana", quantity_kg=190.0, current_temp_c=13.8),
        ]
        states: list[BatchState] = []
        for batch in seeds:
            state = self.engine.add_or_update_batch(batch)
            self.store.record_telemetry(
                event_id=f"evt-{uuid4().hex[:8]}",
                batch_id=state.batch_id,
                crop=state.crop,
                temp_c=state.current_temp_c,
                humidity_pct=86.0,
                remaining_shelf_life_days=state.remaining_shelf_life_days,
                spoilage_risk=state.spoilage_risk,
            )
            states.append(state)
        return states

    def step_telemetry(self, scenario: str = "normal") -> list[BatchState]:
        if not self.engine.batches:
            self.seed_initial_batches()

        updated: list[BatchState] = []
        for batch_id, batch in self.engine.batches.items():
            rule = get_crop_rule(batch.crop)
            optimal = rule["optimal_temp_c"]

            if scenario == "cooling_failure":
                next_temp = round(optimal + self.rng.uniform(9.5, 14.0), 1)
                humidity = round(self.rng.uniform(62.0, 74.0), 1)
            else:
                next_temp = round(optimal + self.rng.uniform(-1.0, 2.2), 1)
                humidity = round(self.rng.uniform(82.0, 92.0), 1)

            state = self.engine.update_temperature(batch_id, next_temp)
            self.store.record_telemetry(
                event_id=f"evt-{uuid4().hex[:8]}",
                batch_id=state.batch_id,
                crop=state.crop,
                temp_c=state.current_temp_c,
                humidity_pct=humidity,
                remaining_shelf_life_days=state.remaining_shelf_life_days,
                spoilage_risk=state.spoilage_risk,
            )
            updated.append(state)
        return updated

    def simulate_mandi_order(self, crop: str, scenario: str = "normal") -> OrderResult:
        rule = get_crop_rule(crop)
        base_qty = rule["daily_demand"] * self.rng.uniform(0.6, 1.2)
        qty = round(base_qty * (3.0 if scenario == "demand_surge" else 1.0), 1)
        order_id = f"ORD-{uuid4().hex[:6].upper()}"
        result = self.engine.fulfill_order_fefo(order_id=order_id, crop=crop, requested_kg=max(5.0, qty))
        self.store.record_order(
            order_id=result.order_id,
            crop=result.crop,
            requested_kg=result.requested_kg,
            fulfilled_kg=result.fulfilled_kg,
            shortfall_kg=result.shortfall_kg,
            stock_out_alert=result.stock_out_alert,
        )
        return result