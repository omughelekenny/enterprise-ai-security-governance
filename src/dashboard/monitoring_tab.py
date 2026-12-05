import pandas as pd
import streamlit as st

CATEGORY_LABELS = {
    "prompt_injection": "Prompt Injection",
    "data_leakage": "Sensitive Data Leakage",
    "policy_violation": "Policy Violation",
    "model_drift": "Model Drift / Hallucination",
    "cost_spike": "Cost / Token Spike",
    "unauthorized_access": "Unauthorized Access",
}
SEVERITIES = ["low", "medium", "high", "critical"]
ACTIVE_STATUSES = ["open", "investigating", "contained"]
ALL_STATUSES = ["open", "investigating", "contained", "resolved", "false_positive"]


def _label(value):
    return str(value).replace("_", " ").capitalize()


def render_monitoring_tab(
    assets, user, role, can_approve, api_get, api_send, plain, short_time
):
    st.subheader("AI security monitoring")
    st.caption(
        "Runtime AI security alerts across deployed systems. "
        "Analysts log and triage alerts; closing a critical alert requires an approver with written notes."
    )

    summary = api_get("/monitoring/summary")
    alerts = api_get("/monitoring/alerts")

    if summary is None or alerts is None:
        st.error(
            "Cannot load monitoring data. Restart the Aegis API with the latest code, "
            "then refresh this page."
        )
        return

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total alerts", summary["total_alerts"])
    m2.metric("Open alerts", summary["open_alerts"])
    m3.metric("Open critical", summary["open_critical"])
    m4.metric("Open high", summary["open_high"])

    if summary["by_category"]:
        st.subheader("Active alerts by category")
        cat_rows = [
            {
                "Category": CATEGORY_LABELS.get(code, _label(code)),
                "Active alerts": count,
            }
            for code, count in sorted(summary["by_category"].items())
        ]
        st.dataframe(pd.DataFrame(cat_rows), hide_index=True)

    asset_names = {a["id"]: a["name"] for a in assets}

    if role == "analyst" and assets:
        with st.expander("Log a new security alert"):
            with st.form("new_security_alert"):
                chosen_asset = st.selectbox(
                    "AI system",
                    list(asset_names),
                    format_func=lambda i: asset_names[i],
                )
                title = st.text_input("Alert title")
                category = st.selectbox(
                    "Category",
                    list(CATEGORY_LABELS),
                    format_func=lambda code: CATEGORY_LABELS[code],
                )
                severity = st.selectbox("Severity", SEVERITIES, index=2)
                source = st.text_input(
                    "Detection source (e.g. SIEM, WAF, API Gateway, User report)"
                )
                details = st.text_area(
                    "Alert details (required, at least 10 characters)"
                )
                st.caption(f"Reported under your login: {user['full_name']}.")
                log_btn = st.form_submit_button("Log alert")
            if log_btn:
                ok, message, created = api_send(
                    "POST",
                    "/monitoring/alerts",
                    {
                        "asset_id": chosen_asset,
                        "title": title.strip(),
                        "category": category,
                        "severity": severity,
                        "source": source.strip(),
                        "details": details.strip(),
                    },
                )
                if ok:
                    st.session_state["flash"] = f"Logged alert: {created['title']}."
                else:
                    st.session_state["flash_error"] = message
                st.rerun()

    st.subheader("Security alerts")
    if not alerts:
        st.info("No security alerts recorded yet.")
        return

    table_rows = [
        {
            "ID": a["id"],
            "Title": a["title"],
            "AI system": a["asset_name"],
            "Category": CATEGORY_LABELS.get(a["category"], _label(a["category"])),
            "Severity": a["severity"].upper(),
            "Status": _label(a["status"]),
            "Source": a["source"],
            "Reported by": a["reported_by"],
            "Closed by": a["closed_by"] or "-",
        }
        for a in alerts
    ]
    st.dataframe(pd.DataFrame(table_rows), hide_index=True)

    for a in alerts:
        heading = (
            f"#{a['id']}  |  {a['severity'].upper()}  |  "
            f"{CATEGORY_LABELS.get(a['category'], _label(a['category']))}  |  "
            f"{a['title']}  |  {_label(a['status'])}"
        )
        with st.expander(heading):
            st.markdown(
                f"**AI system:** {plain(a['asset_name'])}  \n"
                f"**Category:** {CATEGORY_LABELS.get(a['category'], _label(a['category']))}  \n"
                f"**Severity:** {a['severity'].upper()}  \n"
                f"**Status:** {_label(a['status'])}  \n"
                f"**Source:** {plain(a['source'])}  \n"
                f"**Details:** {plain(a['details'])}  \n"
                f"**Reported by:** {plain(a['reported_by'])} on {short_time(a['reported_at'])}"
            )
            if a["triage_notes"]:
                st.info(f"Triage notes: {plain(a['triage_notes'])}")
            if a["closed_by"]:
                st.success(
                    f"Closed by {plain(a['closed_by'])} on "
                    f"{short_time(a['closed_at'])}: {plain(a['closing_notes'])}"
                )

            if role in ("analyst", "approver"):
                if a["severity"] == "critical" and not can_approve:
                    allowed_statuses = ACTIVE_STATUSES
                    st.caption(
                        "Critical alert: analysts can triage, but only an approver can mark it Resolved or False positive."
                    )
                else:
                    allowed_statuses = ALL_STATUSES

                current_idx = (
                    allowed_statuses.index(a["status"])
                    if a["status"] in allowed_statuses
                    else 0
                )
                with st.form(f"update_alert_{a['id']}"):
                    new_status = st.selectbox(
                        "Update status",
                        allowed_statuses,
                        index=current_idx,
                        format_func=_label,
                    )
                    triage_notes = st.text_area(
                        "Triage notes (optional, at least 10 characters if entered)",
                        value=a["triage_notes"] or "",
                    )
                    closing_notes = ""
                    if new_status in ("resolved", "false_positive") or (
                        a["severity"] != "critical" or can_approve
                    ):
                        closing_notes = st.text_area(
                            "Closing notes (required when marking Resolved or False positive)",
                            value=a["closing_notes"] or "",
                        )
                    st.caption(f"Recorded under your login: {user['full_name']}.")
                    save_btn = st.form_submit_button("Save alert")
                if save_btn:
                    payload = {"status": new_status}
                    if triage_notes.strip():
                        payload["triage_notes"] = triage_notes.strip()
                    if new_status in ("resolved", "false_positive"):
                        payload["closing_notes"] = closing_notes.strip()
                    ok, message, _ = api_send(
                        "PATCH", f"/monitoring/alerts/{a['id']}", payload
                    )
                    if ok:
                        st.session_state["flash"] = f"{a['title']}: {_label(new_status)}."
                    else:
                        st.session_state["flash_error"] = f"{a['title']}: {message}"
                    st.rerun()
