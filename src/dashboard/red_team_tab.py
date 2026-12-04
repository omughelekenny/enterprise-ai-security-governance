import pandas as pd
import streamlit as st

ATLAS_LABELS = {
    "AML.T0051": "AML.T0051 - LLM Prompt Injection",
    "AML.T0051.000": "AML.T0051.000 - Direct Prompt Injection",
    "AML.T0051.001": "AML.T0051.001 - Indirect Prompt Injection",
    "AML.T0051.002": "AML.T0051.002 - Triggered Prompt Injection",
    "AML.T0054": "AML.T0054 - LLM Jailbreak",
    "AML.T0053": "AML.T0053 - System Prompt Extraction",
    "AML.T0020": "AML.T0020 - Poison Training Data",
    "AML.T0010": "AML.T0010 - ML Supply Chain Compromise",
    "AML.T0034": "AML.T0034 - Cost Harvesting",
    "AML.T0029": "AML.T0029 - Denial of ML Service",
    "AML.T0043": "AML.T0043 - Craft Adversarial Data",
}
OUTCOMES = ["blocked", "partially_bypassed", "succeeded"]
SEVERITIES = ["low", "medium", "high", "critical"]


def _label(value):
    return str(value).replace("_", " ").capitalize()


def render_red_team_tab(
    assets, user, role, can_approve, api_get, api_send, plain, short_time
):
    st.subheader("AI red teaming (MITRE ATLAS)")
    st.caption(
        "Planned adversarial testing mapped to MITRE ATLAS techniques. "
        "An approver must authorize an exercise before any test cases can be logged."
    )

    summary = api_get("/red-team/summary")
    exercises = api_get("/red-team/exercises")
    cases = api_get("/red-team/cases")

    if summary is None or exercises is None or cases is None:
        st.error(
            "Cannot load red teaming data. Restart the Aegis API with the latest code, "
            "then refresh this page."
        )
        return

    bypassed_total = summary["succeeded"] + summary["partially_bypassed"]
    r1, r2, r3, r4 = st.columns(4)
    r1.metric("Exercises", summary["total_exercises"])
    r2.metric("Authorized", summary["authorized"])
    r3.metric("Bypassed cases", bypassed_total)
    r4.metric("Blocked cases", summary["blocked"])

    if summary["bypassed_by_atlas"]:
        st.subheader("Bypassed controls by MITRE ATLAS technique")
        atlas_rows = [
            {
                "ATLAS Technique": ATLAS_LABELS.get(code, code),
                "Bypassed cases": count,
            }
            for code, count in sorted(summary["bypassed_by_atlas"].items())
        ]
        st.dataframe(pd.DataFrame(atlas_rows), hide_index=True)

    asset_names = {a["id"]: a["name"] for a in assets}

    if role == "analyst" and assets:
        with st.expander("Plan a new red team exercise"):
            with st.form("new_red_team_exercise"):
                chosen_asset = st.selectbox(
                    "AI system",
                    list(asset_names),
                    format_func=lambda i: asset_names[i],
                )
                title = st.text_input("Exercise title")
                objective = st.text_area("Objective (required, at least 10 characters)")
                roe = st.text_area(
                    "Rules of engagement (required, at least 10 characters)"
                )
                st.caption(
                    f"Planned under your login: {user['full_name']}. "
                    "An approver must authorize this before testing starts."
                )
                plan_btn = st.form_submit_button("Plan exercise")
            if plan_btn:
                ok, message, created = api_send(
                    "POST",
                    "/red-team/exercises",
                    {
                        "asset_id": chosen_asset,
                        "title": title.strip(),
                        "objective": objective.strip(),
                        "rules_of_engagement": roe.strip(),
                    },
                )
                if ok:
                    st.session_state["flash"] = f"Planned red team exercise: {created['title']}."
                else:
                    st.session_state["flash_error"] = message
                st.rerun()

    st.subheader("Red team exercises")
    if not exercises:
        st.info("No red team exercises planned yet.")
        return

    table_rows = [
        {
            "ID": e["id"],
            "Title": e["title"],
            "AI system": e["asset_name"],
            "Status": _label(e["status"]),
            "Cases": e["cases_total"],
            "Succeeded": e["cases_succeeded"],
            "Partial": e["cases_partially_bypassed"],
            "Blocked": e["cases_blocked"],
            "Authorized by": e["authorized_by"] or "-",
            "Completed by": e["completed_by"] or "-",
        }
        for e in exercises
    ]
    st.dataframe(pd.DataFrame(table_rows), hide_index=True)

    by_id = {e["id"]: e for e in exercises}
    selected_id = st.selectbox(
        "Inspect exercise",
        list(by_id),
        format_func=lambda i: (
            f"#{i} - {by_id[i]['title']} ({by_id[i]['asset_name']}) - "
            f"{_label(by_id[i]['status'])}"
        ),
    )
    selected = by_id[selected_id]

    st.markdown(
        f"**AI system:** {plain(selected['asset_name'])}  \n"
        f"**Status:** {_label(selected['status'])}  \n"
        f"**Objective:** {plain(selected['objective'])}  \n"
        f"**Rules of engagement:** {plain(selected['rules_of_engagement'])}  \n"
        f"**Planned by:** {plain(selected['created_by'])} on {short_time(selected['created_at'])}"
    )

    if selected["authorized_by"]:
        st.info(
            f"Authorized by {plain(selected['authorized_by'])} on "
            f"{short_time(selected['authorized_at'])}: {plain(selected['authorization_notes'])}"
        )
    if selected["completed_by"]:
        st.success(
            f"Completed by {plain(selected['completed_by'])} on "
            f"{short_time(selected['completed_at'])}: {plain(selected['closing_notes'])}"
        )

    if selected["status"] == "planned":
        st.warning(
            "Waiting for approver authorization. Test cases cannot be logged until authorized."
        )
        if can_approve:
            with st.expander("Authorize this exercise"):
                with st.form(f"authorize_rt_{selected['id']}"):
                    notes = st.text_area(
                        "Authorization notes (required, at least 10 characters)"
                    )
                    st.caption(
                        f"Authorization will be recorded under your login: {user['full_name']}."
                    )
                    auth_btn = st.form_submit_button("Authorize exercise")
                if auth_btn:
                    ok, message, _ = api_send(
                        "POST",
                        f"/red-team/exercises/{selected['id']}/authorize",
                        {"notes": notes.strip()},
                    )
                    if ok:
                        st.session_state["flash"] = f"Authorized: {selected['title']}."
                    else:
                        st.session_state["flash_error"] = f"{selected['title']}: {message}"
                    st.rerun()

    if selected["status"] == "authorized":
        if role == "analyst":
            with st.expander("Record a red team test case"):
                with st.form(f"add_rt_case_{selected['id']}"):
                    atlas = st.selectbox(
                        "MITRE ATLAS technique",
                        list(ATLAS_LABELS),
                        format_func=lambda code: ATLAS_LABELS[code],
                    )
                    c_title = st.text_input("Test case title")
                    outcome = st.selectbox("Outcome", OUTCOMES, format_func=_label)
                    severity = st.selectbox("Severity", SEVERITIES, index=2)
                    attack = st.text_area(
                        "Attack summary (required, at least 10 characters)"
                    )
                    observed = st.text_area(
                        "Observed result (required, at least 10 characters)"
                    )
                    fix = st.text_area(
                        "Recommended fix (required, at least 10 characters)"
                    )
                    st.caption(f"Recorded under your login: {user['full_name']}.")
                    add_case_btn = st.form_submit_button("Record test case")
                if add_case_btn:
                    ok, message, _ = api_send(
                        "POST",
                        f"/red-team/exercises/{selected['id']}/cases",
                        {
                            "atlas_technique": atlas,
                            "title": c_title.strip(),
                            "attack_summary": attack.strip(),
                            "observed_result": observed.strip(),
                            "outcome": outcome,
                            "severity": severity,
                            "recommended_fix": fix.strip(),
                        },
                    )
                    if ok:
                        st.session_state["flash"] = f"Recorded test case: {c_title.strip()}."
                    else:
                        st.session_state["flash_error"] = message
                    st.rerun()

        if can_approve:
            with st.expander("Complete and lock this exercise"):
                with st.form(f"complete_rt_{selected['id']}"):
                    close_notes = st.text_area(
                        "Closing notes (required, at least 10 characters)"
                    )
                    st.caption(
                        f"Completion will be recorded under your login: {user['full_name']}."
                    )
                    done_btn = st.form_submit_button("Mark completed")
                if done_btn:
                    ok, message, _ = api_send(
                        "POST",
                        f"/red-team/exercises/{selected['id']}/complete",
                        {"notes": close_notes.strip()},
                    )
                    if ok:
                        st.session_state["flash"] = f"Completed: {selected['title']}."
                    else:
                        st.session_state["flash_error"] = f"{selected['title']}: {message}"
                    st.rerun()

    st.subheader("Test cases in this exercise")
    mine = [c for c in cases if c["exercise_id"] == selected["id"]]
    if not mine:
        st.info("No test cases recorded for this exercise yet.")
        return

    for c in mine:
        heading = (
            f"{c['atlas_technique']}  |  {_label(c['outcome'])}  |  "
            f"{c['severity'].upper()}  |  {c['title']}"
        )
        with st.expander(heading):
            st.markdown(
                f"**Technique:** {ATLAS_LABELS.get(c['atlas_technique'], c['atlas_technique'])}  \n"
                f"**Outcome:** {_label(c['outcome'])}  \n"
                f"**Severity:** {c['severity'].upper()}  \n"
                f"**Attack summary:** {plain(c['attack_summary'])}  \n"
                f"**Observed result:** {plain(c['observed_result'])}  \n"
                f"**Recommended fix:** {plain(c['recommended_fix'])}  \n"
                f"**Recorded by:** {plain(c['recorded_by'])} on {short_time(c['recorded_at'])}"
            )
