import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

import streamlit as st

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

st.set_page_config(page_title="Cold-Chain & Perishable Control Room", layout="wide")


def api_get(path: str) -> object:
    with urlopen(f"{API_BASE}{path}", timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(path: str, payload: dict[str, object] | None = None) -> object:
    body = json.dumps(payload or {}).encode("utf-8")
    req = Request(
        url=f"{API_BASE}{path}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


st.title("Perishable Inventory & Cold-Chain Control Room")
st.caption("Dynamic shelf-life tracking, FEFO batch allocation, chaos drills, and DuckDB telemetry.")

if "last_order" not in st.session_state:
    st.session_state["last_order"] = None

col_ctrl1, col_ctrl2, col_ctrl3, col_ctrl4 = st.columns(4)

try:
    with col_ctrl1:
        if st.button("Tick Normal Telemetry", use_container_width=True):
            api_post("/simulate/tick?scenario=normal")
            st.rerun()

    with col_ctrl2:
        if st.button("Chaos: Cooling Failure", use_container_width=True):
            api_post("/simulate/tick?scenario=cooling_failure")
            st.rerun()

    with col_ctrl3:
        if st.button("Chaos: Mandi Demand Surge", use_container_width=True):
            st.session_state["last_order"] = api_post("/simulate/order?crop=tomato&scenario=demand_surge")
            st.rerun()

    with col_ctrl4:
        if st.button("Refresh View", use_container_width=True):
            st.rerun()

    batches = api_get("/batches")
    analytics = api_get("/analytics/summary")

    batches_list = batches if isinstance(batches, list) else []
    analytics_dict = analytics if isinstance(analytics, dict) else {}
    orders_summary = analytics_dict.get("orders", {}) if isinstance(analytics_dict.get("orders"), dict) else {}

    high_risk_count = sum(1 for b in batches_list if b.get("spoilage_risk") == "HIGH")
    total_kg = round(sum(float(b.get("quantity_kg", 0.0)) for b in batches_list), 1)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Active Batches", len(batches_list))
    m2.metric("Usable Stock (kg)", total_kg)
    m3.metric("High Spoilage Risk", high_risk_count)
    m4.metric("Stock-Out Alerts", orders_summary.get("stock_out_alerts", 0))

    st.subheader("Active Batches (Sorted by Remaining Shelf Life - FEFO)")
    if batches_list:
        st.dataframe(batches_list, use_container_width=True)
    else:
        st.info("No active non-expired batches available.")

    st.subheader("Dispatch FEFO Order")
    with st.form("fefo_order_form"):
        f1, f2, f3 = st.columns(3)
        order_id = f1.text_input("Order ID", value="ORD-LIVE-1")
        crop = f2.selectbox("Crop", options=["tomato", "milk", "banana"])
        requested_kg = f3.number_input("Requested Quantity (kg)", min_value=1.0, value=75.0, step=5.0)
        submitted = st.form_submit_button("Fulfill via FEFO")
        if submitted:
            st.session_state["last_order"] = api_post(
                "/orders/fefo",
                {"order_id": order_id, "crop": crop, "requested_kg": requested_kg},
            )
            st.rerun()

    if st.session_state["last_order"]:
        st.json(st.session_state["last_order"])

    st.subheader("DuckDB Crop & Order Analytics")
    by_crop = analytics_dict.get("by_crop", [])
    if by_crop:
        st.dataframe(by_crop, use_container_width=True)
    st.json(orders_summary)

except URLError as exc:
    st.error(f"Could not reach FastAPI backend at {API_BASE}: {exc}")