import httpx
import pandas as pd
import streamlit as st

API_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="Aegis AI Governance", page_icon="🛡️", layout="wide")


def api_get(path):
    """Ask the API for data. Return None if the API is not reachable."""
    try:
        response = httpx.get(f"{API_URL}{path}", timeout=10.0)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        return None


st.title("Aegis AI Governance")
st.caption("Intelligence. Security. Accountability.  |  Client: Meridian Trust Bank")

summary = api_get("/assets/summary")
assets = api_get("/assets")

if summary is None or assets is None:
    st.error("Cannot reach the Aegis API. Start it in another terminal, then refresh this page.")
    st.stop()

risk = summary["by_risk_level"]
status = summary["by_approval_status"]

col1, col2, col3, col4 = st.columns(4)
col1.metric("AI systems", summary["total"])
col2.metric("Critical risk", risk.get("critical", 0))
col3.metric("High risk", risk.get("high", 0))
col4.metric("Waiting for decision", status.get("pending_review", 0))

st.subheader("AI system inventory")
if assets:
    columns = ["id", "name", "department", "risk_level",
               "data_sensitivity", "approval_status", "lifecycle_stage"]
    st.dataframe(pd.DataFrame(assets)[columns], hide_index=True)
else:
    st.info("No AI systems registered yet.")
