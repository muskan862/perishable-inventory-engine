from datetime import UTC, datetime, timedelta

from app.engine import InventoryEngine
from app.models import BatchCreate
from app.store import TelemetryStore


def test_fefo_allocates_shortest_remaining_life_first() -> None:
    engine = InventoryEngine()
    now = datetime.now(UTC)

    engine.add_or_update_batch(
        BatchCreate(
            batch_id="FRESH-BATCH",
            crop="tomato",
            quantity_kg=100.0,
            received_at=now - timedelta(hours=6),
            current_temp_c=10.0,
        )
    )
    engine.add_or_update_batch(
        BatchCreate(
            batch_id="OLDER-BATCH",
            crop="tomato",
            quantity_kg=60.0,
            received_at=now - timedelta(days=3),
            current_temp_c=10.0,
        )
    )

    result = engine.fulfill_order_fefo(order_id="ORD-1", crop="tomato", requested_kg=80.0)
    assert result.fulfilled_kg == 80.0
    assert len(result.allocations) == 2
    assert result.allocations[0].batch_id == "OLDER-BATCH"
    assert result.allocations[0].allocated_kg == 60.0
    assert result.allocations[1].batch_id == "FRESH-BATCH"
    assert result.allocations[1].allocated_kg == 20.0


def test_heat_spike_and_stock_out_alert() -> None:
    engine = InventoryEngine()
    engine.add_or_update_batch(
        BatchCreate(
            batch_id="MILK-1",
            crop="milk",
            quantity_kg=40.0,
            current_temp_c=18.0,
        )
    )

    result = engine.fulfill_order_fefo(order_id="ORD-2", crop="milk", requested_kg=50.0)
    assert result.fulfilled_kg == 40.0
    assert result.shortfall_kg == 10.0
    assert result.stock_out_alert is True


def test_duckdb_store_records_and_aggregates() -> None:
    store = TelemetryStore(db_path=":memory:")
    store.record_telemetry(
        event_id="e1",
        batch_id="B1",
        crop="tomato",
        temp_c=12.0,
        humidity_pct=85.0,
        remaining_shelf_life_days=4.5,
        spoilage_risk="MEDIUM",
    )
    store.record_order(
        order_id="O1",
        crop="tomato",
        requested_kg=50.0,
        fulfilled_kg=50.0,
        shortfall_kg=0.0,
        stock_out_alert=False,
    )

    summary = store.analytics_summary()
    assert len(summary["by_crop"]) == 1
    assert summary["by_crop"][0]["crop"] == "tomato"
    assert summary["orders"]["total_orders"] == 1
    store.close()