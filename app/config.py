from pathlib import Path
from typing import Any

import yaml

RULES_PATH = Path(__file__).resolve().parent.parent / "crop_rules.yaml"


def load_rules(path: Path = RULES_PATH) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def get_crop_rule(crop: str, rules_data: dict[str, Any] | None = None) -> dict[str, float]:
    data = rules_data if rules_data is not None else load_rules()
    defaults = data.get("default_rules", {})
    crops = data.get("crops", {})
    crop_cfg = crops.get(crop.lower().strip(), {})

    return {
        "base_shelf_life_days": float(crop_cfg.get("base_shelf_life_days", 5.0)),
        "optimal_temp_c": float(crop_cfg.get("optimal_temp_c", defaults.get("optimal_temp_c", 4.0))),
        "temp_penalty_per_c_per_day": float(
            crop_cfg.get("temp_penalty_per_c_per_day", defaults.get("temp_penalty_per_c_per_day", 0.15))
        ),
        "safety_stock_days": float(crop_cfg.get("safety_stock_days", defaults.get("safety_stock_days", 2.0))),
        "daily_demand": float(crop_cfg.get("daily_demand", defaults.get("default_daily_demand", 25.0))),
    }