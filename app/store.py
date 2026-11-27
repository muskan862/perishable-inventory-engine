from datetime import UTC, datetime
from pathlib import Path

import duckdb

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "inventory.duckdb"


class TelemetryStore:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = duckdb.connect(self.db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry_events (
                event_id VARCHAR,
                batch_id VARCHAR,
                crop VARCHAR,
                temp_c DOUBLE,
                humidity_pct DOUBLE,
                remaining_shelf_life_days DOUBLE,
                spoilage_risk VARCHAR,
                recorded_at TIMESTAMP
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS order_events (
                order_id VARCHAR,
                crop VARCHAR,
                requested_kg DOUBLE,
                fulfilled_kg DOUBLE,
                shortfall_kg DOUBLE,
                stock_out_alert BOOLEAN,
                created_at TIMESTAMP
            )
            """
        )

    def record_telemetry(
        self,
        event_id: str,
        batch_id: str,
        crop: str,
        temp_c: float,
        humidity_pct: float,
        remaining_shelf_life_days: float,
        spoilage_risk: str,
        recorded_at: datetime | None = None,
    ) -> None:
        ts = recorded_at or datetime.now(UTC)
        self.conn.execute(
            """
            INSERT INTO telemetry_events VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                event_id,
                batch_id,
                crop.lower(),
                temp_c,
                humidity_pct,
                remaining_shelf_life_days,
                spoilage_risk,
                ts,
            ],
        )

    def record_order(
        self,
        order_id: str,
        crop: str,
        requested_kg: float,
        fulfilled_kg: float,
        shortfall_kg: float,
        stock_out_alert: bool,
        created_at: datetime | None = None,
    ) -> None:
        ts = created_at or datetime.now(UTC)
        self.conn.execute(
            """
            INSERT INTO order_events VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                order_id,
                crop.lower(),
                requested_kg,
                fulfilled_kg,
                shortfall_kg,
                stock_out_alert,
                ts,
            ],
        )

    def analytics_summary(self) -> dict[str, object]:
        crop_rows = self.conn.execute(
            """
            SELECT
                crop,
                COUNT(*) AS reading_count,
                ROUND(AVG(temp_c), 2) AS avg_temp_c,
                ROUND(MAX(temp_c), 2) AS max_temp_c,
                ROUND(MIN(remaining_shelf_life_days), 2) AS min_remaining_days
            FROM telemetry_events
            GROUP BY crop
            ORDER BY crop
            """
        ).fetchall()

        order_stats = self.conn.execute(
            """
            SELECT
                COUNT(*) AS total_orders,
                COALESCE(ROUND(SUM(requested_kg), 2), 0.0) AS total_requested_kg,
                COALESCE(ROUND(SUM(fulfilled_kg), 2), 0.0) AS total_fulfilled_kg,
                COALESCE(ROUND(SUM(shortfall_kg), 2), 0.0) AS total_shortfall_kg,
                COALESCE(SUM(CASE WHEN stock_out_alert THEN 1 ELSE 0 END), 0) AS stock_out_alerts
            FROM order_events
            """
        ).fetchone()

        return {
            "by_crop": [
                {
                    "crop": r[0],
                    "reading_count": r[1],
                    "avg_temp_c": r[2],
                    "max_temp_c": r[3],
                    "min_remaining_days": r[4],
                }
                for r in crop_rows
            ],
            "orders": {
                "total_orders": order_stats[0] if order_stats else 0,
                "total_requested_kg": order_stats[1] if order_stats else 0.0,
                "total_fulfilled_kg": order_stats[2] if order_stats else 0.0,
                "total_shortfall_kg": order_stats[3] if order_stats else 0.0,
                "stock_out_alerts": order_stats[4] if order_stats else 0,
            },
        }

    def close(self) -> None:
        self.conn.close()