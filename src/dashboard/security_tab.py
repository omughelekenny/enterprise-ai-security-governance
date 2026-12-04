import pandas as pd
import streamlit as st

OWASP_LABELS = {
    "LLM01:2026": "LLM01:2026 - Prompt Injection",
    "LLM02:2026": "LLM02:2026 - Sensitive Information Disclosure",
    "LLM03:2026": "LLM03:2026 - Excessive Agency",
    "LLM04:2026": "LLM04:2026 - Supply Chain",
    "LLM05:2026": "LLM05:2026 - Data and Model Poisoning",
    "LLM06:2026": "LLM06:2026 - Unbounded Consumption",
    "LLM07:2026": "LLM07:2026 - Misinformation",
    "LLM08:2026": "LLM08:2026 - Hidden Context Exposure",
    "LLM09:2026": "LLM09:2026 - Vector and Embedding Weaknesses",
    "LLM10:2026": "LLM10:2026 - Improper Output Handling",
}
SEVERITIES = ["low", "medium", "high", "critical"]
ANALYST_STATUSES = ["open", "in_remediation", "resolved"]
APPROVER_STATUSES = ["open", "in_remediation", "resolved", "accepted_risk"]


def _label(value):
    return str(value).replace("_", " ").capitalize()


def render_security_tab(
    assets, user, role, can_approve, api_get, api_send, plain, short_time
):
    st.subheader("AI security assessment (OWASP LLM)")
    st.caption(
        "Hands-on security testing against the OWASP Top 10 for LLM Applications (2026). "
        "Analysts log and fix findings; only an approver can accept risk or sign off."
    )

    summary = api_get("/security/summary")
    assessments = api_get("/security/assessments")
    findings = api_get("/security/findings")

    if summary is None or assessments is None or findings is None:
        st.error(
            "Cannot load security assessment data. Restart the Aegis API with the latest code, "
            "then refresh this page."
        )
        return

    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Assessments", summary["total_assessments"])
    s2.metric("Open findings", summary["open_findings"])
    s3.metric("Open critical", summary["open_critical"])
    s4.metric("Open high", summary["open_high"])

    if summary["by_owasp_category"]:
        st.subheader("Open findings by OWASP LLM category")
        owasp_rows = [
            {
                "OWASP Category": OWASP_LABELS.get(code, code),
                "Open findings": count,
            }
            for code, count in sorted(summary["by_owasp_category"].items())
        ]
        st.dataframe(pd.DataFrame(owasp_rows), hide_index=True)

    asset_names = {a["id"]: a["name"] for a in assets}

    if role == "analyst" and assets:
        with st.expander("Start a new security assessment"):
            with st.form("new_security_assessment"):
                chosen_asset = st.selectbox(
                    "AI system",
                    list(asset_names),
                    format_func=lambda i: asset_names[i],
                )
                title = st.text_input("Assessment title")
                scope = st.text_area("Scope (required, at least 10 characters)")
                st.caption(f"Created under your login: {user['full_name']}.")
                created_btn = st.form_submit_button("Start assessment")
            if created_btn:
                ok, message, created = api_send(
                    "POST",
                    "/security/assessments",
                    {
                        "asset_id": chosen_asset,
                        "title": title.strip(),
                        "scope": scope.strip(),
                    },
                )
                if ok:
                    st.session_state["flash"] = f"Started security assessment: {created['title']}."
                else:
                    st.session_state["flash_error"] = message
                st.rerun()

    st.subheader("Security assessments")
    if not assessments:
        st.info("No security assessments yet.")
        return

    table_rows = [
        {
            "ID": a["id"],
            "Title": a["title"],
            "AI system": a["asset_name"],
            "Status": _label(a["status"]),
            "Findings": a["findings_total"],
            "Open": a["open_findings"],
            "Open critical": a["open_critical"],
            "Created by": a["created_by"],
            "Signed off by": a["signed_off_by"] or "-",
        }
        for a in assessments
    ]
    st.dataframe(pd.DataFrame(table_rows), hide_index=True)

    by_id = {a["id"]: a for a in assessments}
    selected_id = st.selectbox(
        "Inspect assessment",
        list(by_id),
        format_func=lambda i: (
            f"#{i} - {by_id[i]['title']} ({by_id[i]['asset_name']}) - "
            f"{_label(by_id[i]['status'])}"
        ),
    )
    selected = by_id[selected_id]
    is_open = selected["status"] == "in_progress"

    st.markdown(
        f"**AI system:** {plain(selected['asset_name'])}  \n"
        f"**Status:** {_label(selected['status'])}  \n"
        f"**Scope:** {plain(selected['scope'])}  \n"
        f"**Started by:** {plain(selected['created_by'])} on {short_time(selected['created_at'])}"
    )
    if selected["signed_off_by"]:
        st.success(
            f"Signed off by {plain(selected['signed_off_by'])} on "
            f"{short_time(selected['signed_off_at'])}: {plain(selected['sign_off_notes'])}"
        )

    if is_open and selected["open_critical"] > 0:
        st.warning(
            f"{selected['open_critical']} critical finding(s) are still open or in remediation. "
            "Resolve them or record formal risk acceptance before sign-off."
        )

    if is_open and can_approve:
        with st.expander("Sign off this assessment"):
            with st.form(f"signoff_sec_{selected['id']}"):
                notes = st.text_area("Sign-off notes (required, at least 10 characters)")
                st.caption(f"Sign-off will be recorded under your login: {user['full_name']}.")
                signed_btn = st.form_submit_button("Sign off assessment")
            if signed_btn:
                ok, message, _ = api_send(
                    "POST",
                    f"/security/assessments/{selected['id']}/sign-off",
                    {"notes": notes.strip()},
                )
                if ok:
                    st.session_state["flash"] = f"Signed off: {selected['title']}."
                else:
                    st.session_state["flash_error"] = f"{selected['title']}: {message}"
                st.rerun()

    if is_open and role == "analyst":
        with st.expander("Add an OWASP LLM finding"):
            with st.form(f"add_finding_{selected['id']}"):
                owasp = st.selectbox(
                    "OWASP LLM category",
                    list(OWASP_LABELS),
                    format_func=lambda code: OWASP_LABELS[code],
                )
                f_title = st.text_input("Finding title")
                severity = st.selectbox("Severity", SEVERITIES, index=2)
                evidence = st.text_area("Test evidence (required, at least 10 characters)")
                remediation = st.text_area("Recommended fix (required, at least 10 characters)")
                st.caption(f"Reported under your login: {user['full_name']}.")
                added_btn = st.form_submit_button("Add finding")
            if added_btn:
                ok, message, _ = api_send(
                    "POST",
                    f"/security/assessments/{selected['id']}/findings",
                    {
                        "owasp_category": owasp,
                        "title": f_title.strip(),
                        "severity": severity,
                        "evidence": evidence.strip(),
                        "remediation": remediation.strip(),
                    },
                )
                if ok:
                    st.session_state["flash"] = f"Added finding: {f_title.strip()}."
                else:
                    st.session_state["flash_error"] = message
                st.rerun()

    st.subheader("Findings in this assessment")
    mine = [f for f in findings if f["assessment_id"] == selected["id"]]
    if not mine:
        st.info("No findings recorded for this assessment yet.")
        return

    for f in mine:
        heading = (
            f"{f['owasp_category']}  |  {f['severity'].upper()}  |  "
            f"{f['title']}  |  {_label(f['status'])}"
        )
        with st.expander(heading):
            st.markdown(
                f"**Category:** {OWASP_LABELS.get(f['owasp_category'], f['owasp_category'])}  \n"
                f"**Severity:** {f['severity'].upper()}  \n"
                f"**Status:** {_label(f['status'])}  \n"
                f"**Evidence:** {plain(f['evidence'])}  \n"
                f"**Remediation:** {plain(f['remediation'])}  \n"
                f"**Reported by:** {plain(f['reported_by'])} on {short_time(f['reported_at'])}"
            )
            if f["decided_by"]:
                st.info(
                    f"Risk accepted by {plain(f['decided_by'])} on "
                    f"{short_time(f['decided_at'])}: {plain(f['decision_notes'])}"
                )

            if is_open and role in ("analyst", "approver"):
                allowed_statuses = APPROVER_STATUSES if can_approve else ANALYST_STATUSES
                current_idx = (
                    allowed_statuses.index(f["status"])
                    if f["status"] in allowed_statuses
                    else 0
                )
                with st.form(f"update_finding_{f['id']}"):
                    new_status = st.selectbox(
                        "Update status",
                        allowed_statuses,
                        index=current_idx,
                        format_func=_label,
                    )
                    decision_notes = ""
                    if can_approve:
                        decision_notes = st.text_area(
                            "Risk acceptance notes (required only if choosing Accepted risk)",
                            value=f["decision_notes"] or "",
                        )
                    st.caption(f"Recorded under your login: {user['full_name']}.")
                    save_btn = st.form_submit_button("Save status")
                if save_btn:
                    payload = {"status": new_status}
                    if new_status == "accepted_risk":
                        payload["decision_notes"] = decision_notes.strip()
                    ok, message, _ = api_send(
                        "PATCH", f"/security/findings/{f['id']}", payload
                    )
                    if ok:
                        st.session_state["flash"] = f"{f['title']}: {_label(new_status)}."
                    else:
                        st.session_state["flash_error"] = f"{f['title']}: {message}"
                    st.rerun()
