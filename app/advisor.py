import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

from app.models import BatchState, OrderResult


def build_ops_advisory(
    batches: list[BatchState],
    last_order: OrderResult | None = None,
) -> list[str]:
    notes: list[str] = []

    high_risk = [b for b in batches if b.spoilage_risk == "HIGH"]
    medium_risk = [b for b in batches if b.spoilage_risk == "MEDIUM"]

    for batch in high_risk:
        notes.append(
            f"HIGH RISK [{batch.batch_id} - {batch.crop}]: {batch.remaining_shelf_life_days}d shelf life left "
            f"at {batch.current_temp_c}C. Prioritize immediate FEFO dispatch or nearby mandi transfer."
        )

    for batch in medium_risk:
        notes.append(
            f"MEDIUM RISK [{batch.batch_id} - {batch.crop}]: {batch.remaining_shelf_life_days}d remaining "
            f"at {batch.current_temp_c}C. Verify cooling setpoint and check safety buffer."
        )

    if last_order and last_order.stock_out_alert:
        notes.append(
            f"STOCK ALERT [{last_order.order_id} - {last_order.crop}]: Requested {last_order.requested_kg} kg, "
            f"fulfilled {last_order.fulfilled_kg} kg, shortfall {last_order.shortfall_kg} kg. {last_order.ops_advisory}"
        )

    if not notes:
        notes.append("ALL CLEAR: Active batches are within safe temperature and shelf-life thresholds.")

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return notes

    prompt = (
        "You are a cold-chain operations copilot. Summarize these warehouse alerts into 2 concise, "
        "actionable sentences:\n" + "\n".join(notes)
    )
    req = Request(
        url="https://api.openai.com/v1/chat/completions",
        data=json.dumps(
            {
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
            }
        ).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            content = str(payload["choices"][0]["message"]["content"]).strip()
            if content:
                return [content, *notes]
    except (URLError, TimeoutError, json.JSONDecodeError, KeyError, IndexError, TypeError):
        return notes

    return notes