from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query

from app.advisor import build_ops_advisory
from app.engine import InventoryEngine
from app.models import (
    BatchCreate,
    BatchState,
    OrderRequest,
    OrderResult,
    TelemetryUpdate,
)
from app.simulator import ColdChainSimulator
from app.store import TelemetryStore

engine = InventoryEngine()
store = TelemetryStore()
simulator = ColdChainSimulator(engine=engine, store=store)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    simulator.seed_initial_batches()
    try:
        yield
    finally:
        store.close()


app = FastAPI(
    title="Perishable Inventory & Cold-Chain Engine",
    version="0.3.0",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "day": "3"}


@app.post("/batches", response_model=BatchState)
def upsert_batch(payload: BatchCreate) -> BatchState:
    state = engine.add_or_update_batch(payload)
    store.record_telemetry(
        event_id=f"batch-{state.batch_id}",
        batch_id=state.batch_id,
        crop=state.crop,
        temp_c=state.current_temp_c,
        humidity_pct=85.0,
        remaining_shelf_life_days=state.remaining_shelf_life_days,
        spoilage_risk=state.spoilage_risk,
    )
    return state


@app.get("/batches", response_model=list[BatchState])
def get_batches(crop: str | None = None) -> list[BatchState]:
    return engine.list_active_batches(crop=crop)


@app.post("/telemetry/temperature", response_model=BatchState)
def update_temp(payload: TelemetryUpdate) -> BatchState:
    if payload.batch_id not in engine.batches:
        raise HTTPException(status_code=404, detail="Batch not found")
    state = engine.update_temperature(payload.batch_id, payload.temp_c, payload.recorded_at)
    store.record_telemetry(
        event_id=f"temp-{payload.batch_id}",
        batch_id=state.batch_id,
        crop=state.crop,
        temp_c=state.current_temp_c,
        humidity_pct=85.0,
        remaining_shelf_life_days=state.remaining_shelf_life_days,
        spoilage_risk=state.spoilage_risk,
        recorded_at=payload.recorded_at,
    )
    return state


@app.post("/orders/fefo", response_model=OrderResult)
def create_fefo_order(order: OrderRequest) -> OrderResult:
    result = engine.fulfill_order_fefo(order.order_id, order.crop, order.requested_kg)
    store.record_order(
        order_id=result.order_id,
        crop=result.crop,
        requested_kg=result.requested_kg,
        fulfilled_kg=result.fulfilled_kg,
        shortfall_kg=result.shortfall_kg,
        stock_out_alert=result.stock_out_alert,
    )
    return result


@app.post("/simulate/tick", response_model=list[BatchState])
def simulate_tick(
    scenario: str = Query(default="normal", pattern="^(normal|cooling_failure)$"),
) -> list[BatchState]:
    return simulator.step_telemetry(scenario=scenario)


@app.post("/simulate/order", response_model=OrderResult)
def simulate_order(
    crop: str = Query(default="tomato"),
    scenario: str = Query(default="normal", pattern="^(normal|demand_surge)$"),
) -> OrderResult:
    return simulator.simulate_mandi_order(crop=crop, scenario=scenario)


@app.get("/analytics/summary")
def analytics_summary() -> dict[str, object]:
    return store.analytics_summary()


@app.get("/advisory")
def get_advisory() -> dict[str, list[str]]:
    active = engine.list_active_batches()
    return {"advisories": build_ops_advisory(active)}