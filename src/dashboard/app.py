import re

import httpx
import pandas as pd
import streamlit as st

API_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="Aegis AI Governance", page_icon=":shield:", layout="wide")

DECISIONS = {
    "Approve": "approved",
    "Approve with conditions": "conditionally_approved",
    "Reject": "rejected",
}
RISK_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def plain(text):
    """Untrusted text: escape markdown so it can never become links or images."""
    return re.sub(r"([\\`*_{}\[\]()<>#+!|~$-])", r"\\\1", str(text))


def short_time(value):
    return value[:16].replace("T", " ") + " UTC"


def auth_headers():
    token = st.session_state.get("token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def sign_out_locally(message=None):
    """Forget the login on this screen and go back to the sign-in page."""
    for key in ("token", "user"):
        st.session_state.pop(key, None)
    if message:
        st.session_state["flash_error"] = message
    st.rerun()


def api_get(path, params=None):
    """Ask the API for data. Return None if it is unreachable or refuses."""
    try:
        response = httpx.get(
            f"{API_URL}{path}", params=params, headers=auth_headers(), timeout=10.0
        )
    except httpx.HTTPError:
        return None
    if response.status_code == 401:
        sign_out_locally("Your session ended. Please sign in again.")
    if response.status_code != 200:
        return None
    return response.json()


def api_post(path, body=None, timeout=10.0, ok_codes=(200, 201)):
    """Send something to the API. Return (ok, message). The API makes the rules."""
    try:
        response = httpx.post(
            f"{API_URL}{path}", json=body, headers=auth_headers(), timeout=timeout
        )
    except httpx.HTTPError:
        return False, "Cannot reach the Aegis API, or it took too long to answer."
    if response.status_code == 401:
        sign_out_locally("Your session ended. Please sign in again.")
    if response.status_code in ok_codes:
        return True, ""
    if response.status_code == 403:
        return False, "Your role is not allowed to do this."
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    if isinstance(detail, str):
        return False, detail
    return False, "The form was not accepted. The reason needs at least 10 characters."


def sign_in(username, password):
    try:
        response = httpx.post(
            f"{API_URL}/auth/login",
            json={"username": username.strip().lower(), "password": password},
            timeout=15.0,
        )
    except httpx.HTTPError:
        return False, "Cannot reach the Aegis API. Is it running?"
    if response.status_code == 200:
        data = response.json()
        st.session_state["token"] = data["access_token"]
        st.session_state["user"] = data["user"]
        return True, ""
    return False, "Invalid username or password."


st.title("Aegis AI Governance")
st.caption("Intelligence. Security. Accountability.  |  Client: Meridian Trust Bank")

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))
if "flash_error" in st.session_state:
    st.error(st.session_state.pop("flash_error"))

# ---------------------------------------------------------------------------
# Sign-in screen: nothing else is shown until the API accepts a login
# ---------------------------------------------------------------------------
if "token" not in st.session_state:
    st.subheader("Sign in")
    with st.form("login", clear_on_submit=True):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in")
    st.caption("After 5 wrong passwords an account is locked for 15 minutes.")
    if submitted:
        ok, message = sign_in(username, password)
        if ok:
            st.rerun()
        else:
            st.error(message)
    st.stop()

user = st.session_state["user"]
role = user["role"]
can_approve = role == "approver"
can_advise = role in ("analyst", "approver")

with st.sidebar:
    st.markdown("**Signed in as**")
    st.markdown(plain(user["full_name"]))
    st.caption(f"Role: {role}")
    if st.button("Sign out"):
        api_post("/auth/logout")
        sign_out_locally("You have been signed out.")

summary = api_get("/assets/summary")
assets = api_get("/assets")

if summary is None or assets is None:
    st.error("Cannot reach the Aegis API. Start it in another terminal, then refresh this page.")
    st.stop()

tab_names = ["Overview", "Approval queue", "AI advisor"]
if role == "admin":
    tab_names.append("Audit log")
tabs = st.tabs(tab_names)
tab_overview, tab_queue, tab_advisor = tabs[0], tabs[1], tabs[2]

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
        "and the decision is recorded under their login with their reason."
    )
    if role == "admin":
        st.info(
            "Admins manage users and read the audit log, but cannot approve "
            "systems. That separation of duties is deliberate."
        )
    elif not can_approve:
        st.info(f"Only approvers can record decisions. You are signed in as {role}, so this queue is read-only.")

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

                if can_approve:
                    with st.form(f"decision_{asset['id']}"):
                        choice = st.selectbox("Decision", list(DECISIONS))
                        notes = st.text_area("Reason for your decision (required)")
                        st.caption(
                            f"This decision will be recorded under your login: {user['full_name']}."
                        )
                        submitted = st.form_submit_button("Record decision")

                    if submitted:
                        ok, message = api_post(
                            f"/assets/{asset['id']}/approval",
                            {"decision": DECISIONS[choice], "notes": notes.strip()},
                        )
                        if ok:
                            st.session_state["flash"] = (
                                f"Decision recorded for {asset['name']}: {choice}."
                            )
                        else:
                            st.session_state["flash_error"] = f"{asset['name']}: {message}"
                        st.rerun()


def generate_advisory(asset_id):
    """Ask the API to run the AI advisor. This can take a minute or two."""
    return api_post(
        f"/assets/{asset_id}/advisories", None, timeout=600.0, ok_codes=(201,)
    )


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

        if can_advise:
            if st.button("Ask the AI advisor"):
                with st.spinner("The local AI is reading the record. This can take 1 to 2 minutes..."):
                    ok, message = generate_advisory(asset_id)
                if not ok:
                    st.error(message)
        else:
            st.caption("Only analysts and approvers can request new advice. You can read existing advice.")

        history = api_get(f"/assets/{asset_id}/advisories") or []
        if not history:
            st.info("No advice yet for this system.")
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


# ---------------------------------------------------------------------------
# Audit log tab (admins only). Read only: the API has no edit or delete.
# ---------------------------------------------------------------------------
if role == "admin":
    with tabs[3]:
        st.subheader("Audit log")
        st.caption(
            "Append-only record of who did what. Nothing here can be edited or deleted."
        )
        actions = [
            "All", "login_success", "login_failed", "logout", "user_created",
            "asset_registered", "asset_updated", "approval_recorded",
            "approval_refused", "access_denied",
        ]
        choice = st.selectbox("Show", actions)
        params = {"limit": 200}
        if choice != "All":
            params["action"] = choice
        entries = api_get("/audit-log", params)
        if entries is None:
            st.error("Cannot load the audit log.")
        elif not entries:
            st.info("No entries for this filter.")
        else:
            frame = pd.DataFrame(entries)
            frame["occurred_at"] = frame["occurred_at"].map(short_time)
            columns = ["occurred_at", "action", "outcome", "actor_username",
                       "actor_role", "target_type", "target_id", "detail"]
            st.dataframe(frame[columns], hide_index=True)
