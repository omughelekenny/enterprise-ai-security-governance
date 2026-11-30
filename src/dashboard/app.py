import httpx
import pandas as pd
import streamlit as st

API_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="Aegis AI Governance", page_icon="🛡️", layout="wide")

DECISIONS = {
    "Approve": "approved",
    "Approve with conditions": "conditionally_approved",
    "Reject": "rejected",
}


def api_get(path, params=None):
    """Ask the API for data. Return None if it is not reachable."""
    try:
        response = httpx.get(f"{API_URL}{path}", params=params, timeout=10.0)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        return None


def api_post(path, body):
    """Send a decision to the API. Return (ok, message). The API makes the rules."""
    try:
        response = httpx.post(f"{API_URL}{path}", json=body, timeout=10.0)
    except httpx.HTTPError:
        return False, "Cannot reach the Aegis API."
    if response.status_code == 200:
        return True, ""
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    if isinstance(detail, str):
        return False, detail
    return False, (
        "The form was not accepted. The approver name needs at least 3 "
        "characters and the reason at least 10."
    )


st.title("Aegis AI Governance")
st.caption("Intelligence. Security. Accountability.  |  Client: Meridian Trust Bank")

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))
if "flash_error" in st.session_state:
    st.error(st.session_state.pop("flash_error"))

summary = api_get("/assets/summary")
assets = api_get("/assets")

if summary is None or assets is None:
    st.error("Cannot reach the Aegis API. Start it in another terminal, then refresh this page.")
    st.stop()

tab_overview, tab_queue, tab_advisor = st.tabs(["Overview", "Approval queue", "AI advisor"])

with tab_overview:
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

with tab_queue:
    st.subheader("Systems waiting for a human decision")
    st.caption(
        "Aegis never approves anything by itself. A named person decides, "
        "and the decision is recorded with their reason."
    )

    pending = api_get("/assets", {"approval_status": "pending_review"})
    if pending is None:
        st.error("Cannot load the queue. Is the API running?")
    elif not pending:
        st.success("Nothing is waiting. Every system has a decision.")
    else:
        for asset in pending:
            title = f"{asset['name']}  |  {asset['risk_level'].upper()} risk  |  {asset['department']}"
            with st.expander(title):
                st.write(asset["business_purpose"])
                st.markdown(
                    f"**Owner:** {asset['owner_name']}  \n"
                    f"**Model:** {asset['model_name']} ({asset['model_provider']})  \n"
                    f"**Data sensitivity:** {asset['data_sensitivity']}  \n"
                    f"**Environment:** {asset['deployment_environment']}  \n"
                    f"**Lifecycle stage:** {asset['lifecycle_stage']}"
                )
                if asset["risk_level"] == "critical":
                    st.warning(
                        "Critical-risk systems cannot be fully approved. "
                        "Choose 'Approve with conditions' or 'Reject'."
                    )

                with st.form(f"decision_{asset['id']}"):
                    choice = st.selectbox("Decision", list(DECISIONS))
                    approver = st.text_input("Your full name and role")
                    notes = st.text_area("Reason for your decision (required)")
                    submitted = st.form_submit_button("Record decision")

                if submitted:
                    ok, message = api_post(
                        f"/assets/{asset['id']}/approval",
                        {
                            "decision": DECISIONS[choice],
                            "approved_by": approver.strip(),
                            "notes": notes.strip(),
                        },
                    )
                    if ok:
                        st.session_state["flash"] = (
                            f"Decision recorded for {asset['name']}: {choice}."
                        )
                        st.rerun()
                    else:
                        st.session_state["flash_error"] = f"{asset['name']}: {message}"
                        st.rerun()


# ---------------------------------------------------------------------------
# AI advisor tab
# ---------------------------------------------------------------------------
import re

RISK_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def plain(text):
    """AI text is untrusted. Escape markdown so it can never become links or images."""
    return re.sub(r"([\\`*_{}\[\]()<>#+!|~$-])", r"\\\1", str(text))


def short_time(value):
    return value[:16].replace("T", " ") + " UTC"


def generate_advisory(asset_id):
    """Ask the API to run the AI advisor. This can take a minute or two."""
    try:
        response = httpx.post(f"{API_URL}/assets/{asset_id}/advisories", timeout=600.0)
    except httpx.HTTPError:
        return False, "The advisor request timed out or the API is not reachable."
    if response.status_code == 201:
        return True, ""
    return False, "The API could not create an advisory."


def comparison_flag(human, ai):
    if ai is None:
        return "No advice yet"
    if RISK_ORDER[ai] > RISK_ORDER[human]:
        return "AI rates HIGHER - review"
    if RISK_ORDER[ai] < RISK_ORDER[human]:
        return "AI rates lower"
    return "Agree"


with tab_advisor:
    st.subheader("AI risk advisor")
    st.caption(
        "Advice only. The AI never changes a rating or approves anything. "
        "Risk decisions belong to named people."
    )

    if not assets:
        st.info("No AI systems registered yet.")
    else:
        names = {a["id"]: f"{a['id']}. {a['name']}" for a in assets}
        asset_id = st.selectbox(
            "Choose an AI system", list(names), format_func=lambda i: names[i]
        )
        asset = next(a for a in assets if a["id"] == asset_id)

        if st.button("Ask the AI advisor"):
            with st.spinner("The local AI is reading the record. This can take 1 to 2 minutes..."):
                ok, message = generate_advisory(asset_id)
            if not ok:
                st.error(message)

        history = api_get(f"/assets/{asset_id}/advisories") or []
        if not history:
            st.info("No advice yet for this system. Press the button above.")
        else:
            latest = history[0]
            col_a, col_b, col_c = st.columns(3)
            col_a.metric("Human rating", asset["risk_level"].upper())
            col_b.metric("AI suggestion", latest["suggested_risk_level"].upper())
            col_c.metric(
                "Source", "Local AI" if latest["source"] == "ollama" else "Rules engine"
            )

            flag = comparison_flag(asset["risk_level"], latest["suggested_risk_level"])
            if flag.startswith("AI rates HIGHER"):
                st.warning("The AI rates this system higher than the human rating. Worth a second look.")
            elif flag == "AI rates lower":
                st.info("The AI rates this system lower than the human rating.")
            else:
                st.success("The AI and the human rating agree.")

            if latest["source"] != "ollama":
                st.info(
                    "The local AI was unavailable or gave unusable output, so the built-in "
                    f"rules engine produced this advice (reason: {latest['fallback_reason']})."
                )

            st.markdown("**Summary**")
            st.markdown(plain(latest["summary"]))
            st.markdown("**Risk observations**")
            for item in latest["risk_observations"]:
                st.markdown("- " + plain(item))
            st.markdown("**Suggested mitigations**")
            for item in latest["recommended_mitigations"]:
                st.markdown("- " + plain(item))
            st.caption(
                f"Generated {short_time(latest['generated_at'])} by {latest['generator']} "
                f"(prompt {latest['prompt_version']}). {latest['notice']}"
            )

        st.subheader("AI vs human: all systems")
        rows = []
        for a in assets:
            advice = api_get(f"/assets/{a['id']}/advisories") or []
            newest = advice[0] if advice else None
            ai_level = newest["suggested_risk_level"] if newest else None
            rows.append(
                {
                    "System": a["name"],
                    "Human rating": a["risk_level"],
                    "AI suggestion": ai_level or "-",
                    "Result": comparison_flag(a["risk_level"], ai_level),
                    "Source": (
                        "-" if not newest
                        else "Local AI" if newest["source"] == "ollama" else "Rules engine"
                    ),
                    "Advised on": short_time(newest["generated_at"]) if newest else "-",
                }
            )
        st.dataframe(pd.DataFrame(rows), hide_index=True)
