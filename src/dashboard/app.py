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

tab_names = ["Overview", "Approval queue", "AI advisor", "Governance", "Compliance", "Risk intelligence", "Security", "Red teaming", "Monitoring"]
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
    with tabs[-1]:
        st.subheader("Audit log")
        st.caption(
            "Append-only record of who did what. Nothing here can be edited or deleted."
        )
        actions = [
            "All", "login_success", "login_failed", "logout", "user_created",
            "asset_registered", "asset_updated", "approval_recorded",
            "approval_refused", "access_denied", "policy_created",
            "policy_updated", "policy_activated", "policy_retired",
            "responsibility_assigned", "responsibility_removed",
            "assessment_recorded", "assessment_signed_off",
            "risk_assessment_created", "risk_assessment_decided",
            "security_assessment_created", "security_assessment_signed_off",
            "security_finding_created", "security_finding_updated",
            "red_team_exercise_planned", "red_team_exercise_authorized",
            "red_team_exercise_completed", "red_team_case_recorded",
            "security_alert_created", "security_alert_updated", "security_alert_closed",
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


# ---------------------------------------------------------------------------
# Governance tab: policies, responsibilities and gaps
# ---------------------------------------------------------------------------
CATEGORIES = [
    "acceptable_use", "human_oversight", "data_protection",
    "third_party_ai", "incident_response", "other",
]
RESPONSIBILITY_TYPES = ["accountable", "responsible", "consulted", "informed"]


def label(value):
    return str(value).replace("_", " ").capitalize()


def api_send(method, path, body=None, timeout=15.0):
    """Send a change to the API. Return (ok, message, data). The API makes the rules."""
    try:
        response = httpx.request(
            method, f"{API_URL}{path}", json=body, headers=auth_headers(), timeout=timeout
        )
    except httpx.HTTPError:
        return False, "Cannot reach the Aegis API, or it took too long to answer.", None
    if response.status_code == 401:
        sign_out_locally("Your session ended. Please sign in again.")
    if response.status_code in (200, 201):
        return True, "", response.json()
    if response.status_code == 403:
        return False, "Your role is not allowed to do this.", None
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    if isinstance(detail, str):
        return False, detail, None
    if isinstance(detail, list) and detail:
        first = detail[0]
        field = ".".join(str(x) for x in first.get("loc", [])[1:]) or "form"
        return False, f"{field}: {first.get('msg', 'not accepted')}", None
    return False, "The form was not accepted.", None


with tabs[3]:
    st.subheader("AI governance")
    st.caption(
        "Policies say what the rules are. Responsibilities say who answers for them. "
        "A named human activates every policy."
    )

    policies = api_get("/policies")
    gap_report = api_get("/governance/gaps")
    people = api_get("/responsibilities")

    if policies is None or gap_report is None or people is None:
        st.error("Cannot load the governance data. Is the API running with the latest code?")
    else:
        asset_names = {a["id"]: a["name"] for a in assets}

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Active policies", gap_report["active_policies"])
        c2.metric("Awaiting activation", sum(p["status"] == "draft" for p in policies))
        c3.metric("No accountable person", len(gap_report["assets_without_accountable"]))
        c4.metric("Reviews overdue", len(gap_report["policies_overdue_review"]))

        no_gaps = True
        if gap_report["assets_without_accountable"]:
            no_gaps = False
            st.warning(
                "No accountable person for: "
                + ", ".join(plain(i["name"]) for i in gap_report["assets_without_accountable"])
            )
        if gap_report["assets_without_active_policy"]:
            no_gaps = False
            st.warning(
                "Not covered by any active policy: "
                + ", ".join(plain(i["name"]) for i in gap_report["assets_without_active_policy"])
            )
        for item in gap_report["policies_overdue_review"]:
            no_gaps = False
            st.warning(f"Review overdue: {plain(item['title'])} (was due {item['review_due']})")
        if no_gaps:
            st.success("No governance gaps found.")

        st.subheader("Who is accountable for each AI system")
        rows = []
        for a in assets:
            mine = [r for r in people if r["asset_id"] == a["id"]]
            accountable = next(
                (
                    f"{r['assignee_name']} ({r['assignee_title']})"
                    for r in mine
                    if r["responsibility_type"] == "accountable"
                ),
                "- nobody -",
            )
            others = ", ".join(
                f"{r['responsibility_type']}: {r['assignee_name']}"
                for r in mine
                if r["responsibility_type"] != "accountable"
            ) or "-"
            rows.append({"System": a["name"], "Accountable": accountable, "Others": others})
        st.dataframe(pd.DataFrame(rows), hide_index=True)

        st.subheader("Policies")
        if not policies:
            st.info("No policies yet.")
        for p in policies:
            title = f"{p['title']}  |  {p['status'].upper()}  |  version {p['version']}"
            with st.expander(title):
                st.markdown(plain(p["body"]))
                if p["applies_to_all"]:
                    scope = "All AI systems"
                else:
                    scope = ", ".join(
                        asset_names.get(i, f"#{i}") for i in p["asset_ids"]
                    ) or "None chosen yet"
                st.markdown(
                    f"**Category:** {label(p['category'])}  \n"
                    f"**Owner role:** {plain(p['owner_role'])}  \n"
                    f"**Applies to:** {plain(scope)}  \n"
                    f"**Review due:** {p['review_due'] or 'not set'}  \n"
                    f"**Drafted by:** {plain(p['created_by'])}"
                )
                if p["decided_by"]:
                    st.markdown(
                        f"**Last decision by:** {plain(p['decided_by'])} on "
                        f"{short_time(p['decided_at'])}  \n"
                        f"**Reason:** {plain(p['decision_notes'])}"
                    )
                mine = [r for r in people if r["policy_id"] == p["id"]]
                if mine:
                    st.markdown("**Who answers for it**")
                    for r in mine:
                        st.markdown(
                            f"- {label(r['responsibility_type'])}: "
                            f"{plain(r['assignee_name'])} ({plain(r['assignee_title'])})"
                        )

                if can_approve and p["status"] in ("draft", "active"):
                    action = "activate" if p["status"] == "draft" else "retire"
                    with st.form(f"policy_{action}_{p['id']}"):
                        notes = st.text_area(f"Reason to {action} this policy (required)")
                        st.caption(
                            f"This decision will be recorded under your login: {user['full_name']}."
                        )
                        go = st.form_submit_button(f"{action.capitalize()} policy")
                    if go:
                        ok, message, _ = api_send(
                            "POST", f"/policies/{p['id']}/{action}", {"notes": notes.strip()}
                        )
                        if ok:
                            done = "activated" if action == "activate" else "retired"
                            st.session_state["flash"] = f"{p['title']}: {done}."
                        else:
                            st.session_state["flash_error"] = f"{p['title']}: {message}"
                        st.rerun()

        if role == "analyst":
            st.subheader("Analyst tools")
            with st.expander("Draft a new policy"):
                with st.form("new_policy"):
                    title = st.text_input("Title")
                    category = st.selectbox("Category", CATEGORIES, format_func=label)
                    body = st.text_area("Policy text")
                    owner_role = st.text_input("Owner role (for example Head of Compliance)")
                    applies_to_all = st.checkbox("Applies to all AI systems")
                    covered = st.multiselect(
                        "...or choose the systems it covers",
                        list(asset_names),
                        format_func=lambda i: asset_names[i],
                    )
                    review_due = st.date_input("Review due (optional)", value=None)
                    saved = st.form_submit_button("Save as draft")
                if saved:
                    payload = {
                        "title": title.strip(),
                        "category": category,
                        "body": body.strip(),
                        "owner_role": owner_role.strip(),
                        "applies_to_all": applies_to_all,
                    }
                    if review_due:
                        payload["review_due"] = review_due.isoformat()
                    ok, message, created = api_send("POST", "/policies", payload)
                    if not ok:
                        st.session_state["flash_error"] = message
                    elif covered and not applies_to_all:
                        ok, message, _ = api_send(
                            "PUT", f"/policies/{created['id']}/assets", {"asset_ids": covered}
                        )
                        if ok:
                            st.session_state["flash"] = f"Draft saved: {created['title']}."
                        else:
                            st.session_state["flash_error"] = (
                                f"Draft saved, but linking the systems failed: {message}"
                            )
                    else:
                        st.session_state["flash"] = f"Draft saved: {created['title']}."
                    st.rerun()

            with st.expander("Assign a responsibility"):
                targets = {f"asset:{a['id']}": f"AI system: {a['name']}" for a in assets}
                targets.update({f"policy:{p['id']}": f"Policy: {p['title']}" for p in policies})
                with st.form("new_responsibility"):
                    target = st.selectbox("For", list(targets), format_func=lambda k: targets[k])
                    rtype = st.selectbox("Role", RESPONSIBILITY_TYPES, format_func=label)
                    person = st.text_input("Person's name")
                    job = st.text_input("Job title")
                    note = st.text_input("What they answer for (optional)")
                    assigned = st.form_submit_button("Assign")
                if assigned:
                    kind, _, number = target.partition(":")
                    payload = {
                        "responsibility_type": rtype,
                        "assignee_name": person.strip(),
                        "assignee_title": job.strip(),
                    }
                    if note.strip():
                        payload["description"] = note.strip()
                    payload["asset_id" if kind == "asset" else "policy_id"] = int(number)
                    ok, message, _ = api_send("POST", "/responsibilities", payload)
                    if ok:
                        st.session_state["flash"] = f"Assigned {label(rtype)}: {person.strip()}."
                    else:
                        st.session_state["flash_error"] = message
                    st.rerun()


# ---------------------------------------------------------------------------
# Compliance tab: self-assessment coverage (not a certification)
# ---------------------------------------------------------------------------
def coverage_row(item, name_label, name):
    return {
        name_label: name,
        "Requirements": item["total"],
        "Met": item["met"],
        "Partially met": item["partially_met"],
        "Not met": item["not_met"],
        "Not applicable": item["not_applicable"],
        "Not assessed": item["not_assessed"],
        "% met": f"{item['percent_met']}%",
    }


with tabs[4]:
    st.subheader("Compliance mapping")
    st.caption(
        "A self-assessment against NIST AI RMF, ISO/IEC 42001, the OWASP Top 10 for LLM "
        "Applications and MITRE ATLAS. It is not a certification or an audit. Only an "
        "approver can mark a requirement met or not applicable."
    )

    coverage = api_get("/compliance/coverage")
    if coverage is None:
        st.error("Cannot load compliance data. Is the API running with the latest code?")
    elif not coverage:
        st.info("No frameworks loaded yet. Run the compliance seed scripts.")
    else:
        st.markdown("**Coverage by framework**")
        st.dataframe(
            pd.DataFrame(
                [coverage_row(f, "Framework", f"{f['name']} ({f['version']})") for f in coverage]
            ),
            hide_index=True,
        )
        st.caption(
            "A requirement that applies to each AI system counts once per system, so the "
            "totals grow when you register more systems. '% met' leaves out items marked "
            "not applicable. 'Not assessed' means nobody has recorded a status yet, not "
            "that it is failing."
        )

        st.markdown("**Coverage by AI system**")
        for f in coverage:
            with st.expander(f"{f['name']}: by AI system"):
                if not f["systems"]:
                    st.info("No AI systems registered yet.")
                else:
                    st.dataframe(
                        pd.DataFrame(
                            [coverage_row(s, "AI system", s["asset_name"]) for s in f["systems"]]
                        ),
                        hide_index=True,
                    )


# ---------------------------------------------------------------------------
# Compliance tab, part 2: the requirement matrix (read only)
# ---------------------------------------------------------------------------
STATUS_LABELS = {
    "met": "Met",
    "partially_met": "Partially met",
    "not_met": "Not met",
    "not_applicable": "Not applicable",
}


def status_text(assessment):
    return STATUS_LABELS[assessment["status"]] if assessment else "Not assessed"


with tabs[4]:
    st.subheader("Requirement matrix")
    framework_list = api_get("/compliance/frameworks")
    if framework_list is None:
        st.error("Cannot load the frameworks. Is the API running with the latest code?")
    elif not framework_list:
        st.info("No frameworks loaded yet. Run the compliance seed scripts.")
    else:
        framework_names = {f["code"]: f"{f['name']} ({f['version']})" for f in framework_list}
        code = st.selectbox(
            "Framework", list(framework_names),
            format_func=lambda c: framework_names[c], key="matrix_framework",
        )
        requirements = api_get(f"/compliance/frameworks/{code}/requirements")
        recorded = api_get("/compliance/assessments", {"framework": code})
        policy_rows = api_get("/policies") or []
        policy_titles = {p["id"]: p["title"] for p in policy_rows}

        if requirements is None or recorded is None:
            st.error("Cannot load this framework's requirements.")
        elif not requirements:
            st.info("This framework has no requirements loaded.")
        else:
            found = {(a["requirement_id"], a["asset_id"]): a for a in recorded}

            grid = []
            for r in requirements:
                per_system = r["scope"] == "system"
                row = {
                    "Ref": r["ref"],
                    "Requirement": r["title"],
                    "Applies to": "Each AI system" if per_system else "Whole bank",
                    "Whole bank": "-" if per_system else status_text(found.get((r["id"], None))),
                }
                for a in assets:
                    row[a["name"]] = status_text(found.get((r["id"], a["id"]))) if per_system else "-"
                grid.append(row)
            st.dataframe(pd.DataFrame(grid), hide_index=True)
            st.caption(
                "A dash means that cell does not apply. 'Not assessed' means nobody has "
                "recorded a status yet."
            )

            st.markdown("**Look at one requirement**")
            choices = {r["id"]: f"{r['ref']}: {r['title']}" for r in requirements}
            picked = st.selectbox(
                "Requirement", list(choices),
                format_func=lambda i: choices[i], key="matrix_requirement",
            )
            req = next(r for r in requirements if r["id"] == picked)
            st.markdown(plain(req["description"]))

            if req["scope"] == "organisation":
                targets = [(None, "Whole bank")]
            else:
                targets = [(a["id"], a["name"]) for a in assets]
            if not targets:
                st.info("No AI systems registered yet.")
            for asset_id, target_name in targets:
                item = found.get((req["id"], asset_id))
                with st.expander(f"{plain(target_name)}: {status_text(item)}"):
                    if item is None:
                        st.write("Nobody has recorded a status yet.")
                        continue
                    st.markdown(f"**Evidence:** {plain(item['evidence'])}")
                    if item["policy_id"] is not None:
                        title = policy_titles.get(item["policy_id"], f"policy #{item['policy_id']}")
                        st.markdown(f"**Backed by policy:** {plain(title)}")
                    st.markdown(
                        f"**Recorded by:** {plain(item['assessed_by'])} on "
                        f"{short_time(item['updated_at'])}"
                    )
                    if item["decided_by"]:
                        st.markdown(
                            f"**Signed off by:** {plain(item['decided_by'])} on "
                            f"{short_time(item['decided_at'])}"
                        )
                    else:
                        st.caption("Not signed off by an approver.")


# ---------------------------------------------------------------------------
# Compliance tab, part 3: role-aware assess and sign-off form
# ---------------------------------------------------------------------------
with tabs[4]:
    st.subheader("Record an assessment")
    picked_code = st.session_state.get("matrix_framework")
    picked_req = st.session_state.get("matrix_requirement")

    if role not in ("analyst", "approver"):
        st.info(
            f"Only analysts and approvers can record assessments. You are signed in as "
            f"{role}, so this tab is read-only for you."
        )
    elif picked_code is None or picked_req is None:
        st.info("Pick a requirement in the matrix above first.")
    else:
        req_list = api_get(f"/compliance/frameworks/{picked_code}/requirements") or []
        req = next((r for r in req_list if r["id"] == picked_req), None)
        if req is None:
            st.info("Pick a requirement in the matrix above first.")
        else:
            st.markdown(f"**{plain(req['ref'])}: {plain(req['title'])}**")
            st.markdown(plain(req["description"]))

            target_id = None
            target_name = "Whole bank"
            ready = True
            if req["scope"] == "system":
                if not assets:
                    st.info("Register an AI system first.")
                    ready = False
                else:
                    system_names = {a["id"]: a["name"] for a in assets}
                    target_id = st.selectbox(
                        "AI system", list(system_names),
                        format_func=lambda i: system_names[i], key="assess_asset",
                    )
                    target_name = system_names[target_id]
            else:
                st.caption("This requirement is assessed once for the whole bank.")

            if ready:
                found_rows = api_get(
                    "/compliance/assessments", {"requirement_id": req["id"]}
                ) or []
                current = next((a for a in found_rows if a["asset_id"] == target_id), None)
                if current is not None and current["decided_by"]:
                    if role == "analyst":
                        st.warning(
                            f"This is signed off by {plain(current['decided_by'])}. Saving a "
                            "change here clears the sign-off, and an approver has to sign off again."
                        )
                    else:
                        st.caption(
                            f"Currently {status_text(current)} and signed off by "
                            f"{plain(current['decided_by'])}."
                        )
                elif current is not None:
                    st.caption(f"Currently {status_text(current)}, not signed off.")

                if role == "analyst":
                    allowed = ["not_met", "partially_met"]
                    st.caption("Only an approver can mark a requirement Met or Not applicable.")
                else:
                    allowed = ["met", "partially_met", "not_met", "not_applicable"]

                policy_rows = api_get("/policies") or []
                policy_options = {None: "No policy"}
                for p in policy_rows:
                    policy_options[p["id"]] = f"{p['title']} ({p['status']})"

                with st.form(f"assess_{req['id']}_{target_id}"):
                    new_status = st.selectbox(
                        "Status", allowed, format_func=lambda s: STATUS_LABELS[s]
                    )
                    evidence_text = st.text_area(
                        "Evidence (required, at least 10 characters)"
                    )
                    chosen_policy = st.selectbox(
                        "Policy that backs this up (optional)",
                        list(policy_options), format_func=lambda i: policy_options[i],
                    )
                    st.caption(
                        "Only an active policy can be evidence for Met. "
                        f"This will be recorded under your login: {user['full_name']}."
                    )
                    saved = st.form_submit_button("Save assessment")

                if saved:
                    payload = {
                        "requirement_id": req["id"],
                        "status": new_status,
                        "evidence": evidence_text.strip(),
                    }
                    if target_id is not None:
                        payload["asset_id"] = target_id
                    if chosen_policy is not None:
                        payload["policy_id"] = chosen_policy
                    ok, message, _ = api_send("PUT", "/compliance/assessments", payload)
                    if ok:
                        st.session_state["flash"] = (
                            f"{req['ref']} on {target_name}: {STATUS_LABELS[new_status]}."
                        )
                    else:
                        st.session_state["flash_error"] = f"{req['ref']}: {message}"
                    st.rerun()


# ---------------------------------------------------------------------------
# Risk intelligence tab: plain rules 0-100 scoring and human-approved ratings
# ---------------------------------------------------------------------------
RISK_LEVELS = ["low", "medium", "high", "critical"]
DRIFT_LABELS = {
    "under_rated": "Under-rated - review",
    "over_rated": "Over-rated",
    "aligned": "Aligned",
}
RISK_DECISIONS = {
    "Accept proposed rating": "accepted",
    "Reject proposal": "rejected",
}

with tabs[5]:
    st.subheader("AI risk intelligence")
    st.caption(
        "Plain-rules 0 to 100 scoring across inherent risk (45), governance gaps (25), "
        "and compliance posture (30). The score advises; a named approver decides any rating change."
    )

    portfolio = api_get("/risk/portfolio")
    risk_assessments = api_get("/risk/assessments")

    if portfolio is None or risk_assessments is None:
        st.error(
            "Cannot load risk intelligence data. Restart the Aegis API with the latest code, "
            "then refresh this page."
        )
    else:
        profiles = portfolio["profiles"]
        asset_name_map = {a["id"]: a["name"] for a in assets}

        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Average risk score", f"{portfolio['average_score']}/100")
        r2.metric("Highest score", f"{portfolio['highest_score']}/100")
        r3.metric("Under-rated systems", portfolio["under_rated_count"])
        r4.metric("Pending reviews", portfolio["pending_assessments"])

        st.subheader("Portfolio risk ranking")
        if not profiles:
            st.info("No AI systems registered yet.")
        else:
            rank_rows = []
            for p in profiles:
                rank_rows.append(
                    {
                        "System": p["asset_name"],
                        "Department": p["department"],
                        "Score (/100)": p["total_score"],
                        "Inherent (/45)": p["inherent_score"],
                        "Governance (/25)": p["governance_score"],
                        "Compliance (/30)": p["compliance_score"],
                        "Computed": p["computed_risk_level"],
                        "Human": p["human_risk_level"],
                        "Drift": DRIFT_LABELS.get(p["rating_drift"], p["rating_drift"]),
                        "Latest AI": p["latest_ai_risk_level"] or "-",
                    }
                )
            st.dataframe(pd.DataFrame(rank_rows), hide_index=True)

            st.subheader("Factor breakdown by system")
            profile_by_id = {p["asset_id"]: p for p in profiles}
            selected_risk_asset_id = st.selectbox(
                "Inspect risk factors for",
                list(profile_by_id),
                format_func=lambda i: (
                    f"{profile_by_id[i]['asset_name']} "
                    f"({profile_by_id[i]['total_score']}/100 - "
                    f"{profile_by_id[i]['computed_risk_level'].upper()})"
                ),
            )
            sel = profile_by_id[selected_risk_asset_id]

            f1, f2, f3, f4 = st.columns(4)
            f1.metric("Total score", f"{sel['total_score']}/100")
            f2.metric("Inherent", f"{sel['inherent_score']}/45")
            f3.metric("Governance", f"{sel['governance_score']}/25")
            f4.metric("Compliance", f"{sel['compliance_score']}/30")

            if sel["rating_drift"] == "under_rated":
                st.warning(
                    f"Computed level ({sel['computed_risk_level'].upper()}) is higher than "
                    f"the human rating ({sel['human_risk_level'].upper()}). Worth a review."
                )
            elif sel["rating_drift"] == "over_rated":
                st.info(
                    f"Computed level ({sel['computed_risk_level'].upper()}) is lower than "
                    f"the human rating ({sel['human_risk_level'].upper()})."
                )
            else:
                st.success(
                    f"Computed level ({sel['computed_risk_level'].upper()}) matches the human rating."
                )

            factor_rows = [
                {
                    "Dimension": f["dimension"].capitalize(),
                    "Factor": f["label"],
                    "Points": f"{f['points']} / {f['max_points']}",
                    "Detail": f["detail"],
                }
                for f in sel["factors"]
            ]
            st.dataframe(pd.DataFrame(factor_rows), hide_index=True)
            st.caption(f"Engine: {sel['engine_version']}. {sel['notice']}")

            if role == "analyst":
                has_pending = any(
                    a["asset_id"] == sel["asset_id"] and a["status"] == "pending_review"
                    for a in risk_assessments
                )
                with st.expander("Submit a risk rating proposal"):
                    if has_pending:
                        st.info(
                            "This system already has a pending risk assessment waiting for an approver."
                        )
                    else:
                        default_idx = RISK_LEVELS.index(sel["computed_risk_level"])
                        with st.form(f"propose_risk_{sel['asset_id']}"):
                            proposed = st.selectbox(
                                "Proposed risk level", RISK_LEVELS, index=default_idx
                            )
                            rationale = st.text_area(
                                "Rationale (required, at least 10 characters)"
                            )
                            st.caption(
                                f"Submitted under your login: {user['full_name']}. "
                                "An approver must accept this before the system rating changes."
                            )
                            submit_prop = st.form_submit_button("Submit proposal")
                        if submit_prop:
                            ok, message, _ = api_send(
                                "POST",
                                f"/risk/assets/{sel['asset_id']}/assessments",
                                {
                                    "proposed_risk_level": proposed,
                                    "rationale": rationale.strip(),
                                },
                            )
                            if ok:
                                st.session_state["flash"] = (
                                    f"Risk proposal submitted for {sel['asset_name']}: "
                                    f"{sel['human_risk_level']} -> {proposed}."
                                )
                            else:
                                st.session_state["flash_error"] = f"{sel['asset_name']}: {message}"
                            st.rerun()

        st.subheader("Pending risk rating proposals")
        pending_risk = [a for a in risk_assessments if a["status"] == "pending_review"]
        if not pending_risk:
            st.success("No pending risk rating proposals.")
        else:
            if not can_approve:
                st.info(
                    f"Only approvers can accept or reject risk rating proposals. "
                    f"You are signed in as {role}, so this queue is read-only."
                )
            for item in pending_risk:
                sys_name = asset_name_map.get(item["asset_id"], f"Asset #{item['asset_id']}")
                exp_title = (
                    f"{sys_name}  |  {item['previous_risk_level'].upper()} -> "
                    f"{item['proposed_risk_level'].upper()}  |  Score {item['total_score']}/100"
                )
                with st.expander(exp_title):
                    st.markdown(
                        f"**Score snapshot:** {item['total_score']}/100 "
                        f"(Inherent {item['inherent_score']}/45, "
                        f"Governance {item['governance_score']}/25, "
                        f"Compliance {item['compliance_score']}/30)  \n"
                        f"**Computed level:** {item['computed_risk_level'].upper()}  \n"
                        f"**Proposed by:** {plain(item['assessed_by'])} on "
                        f"{short_time(item['assessed_at'])}  \n"
                        f"**Rationale:** {plain(item['rationale'])}"
                    )
                    if can_approve:
                        st.caption(
                            "Accepting a rating change on an already-approved system resets "
                            "its approval status to pending review."
                        )
                        with st.form(f"decide_risk_{item['id']}"):
                            choice = st.selectbox("Decision", list(RISK_DECISIONS))
                            notes = st.text_area(
                                "Reason for your decision (required, at least 10 characters)"
                            )
                            st.caption(
                                f"This decision will be recorded under your login: {user['full_name']}."
                            )
                            decided_btn = st.form_submit_button("Record decision")
                        if decided_btn:
                            ok, message, _ = api_send(
                                "POST",
                                f"/risk/assessments/{item['id']}/decision",
                                {
                                    "decision": RISK_DECISIONS[choice],
                                    "notes": notes.strip(),
                                },
                            )
                            if ok:
                                st.session_state["flash"] = (
                                    f"Risk assessment for {sys_name}: {choice}."
                                )
                            else:
                                st.session_state["flash_error"] = f"{sys_name}: {message}"
                            st.rerun()

        completed_risk = [a for a in risk_assessments if a["status"] != "pending_review"]
        if completed_risk:
            st.subheader("Completed risk assessments")
            hist_rows = []
            for item in completed_risk:
                sys_name = asset_name_map.get(item["asset_id"], f"Asset #{item['asset_id']}")
                hist_rows.append(
                    {
                        "Assessed on": short_time(item["assessed_at"]),
                        "System": sys_name,
                        "Score": f"{item['total_score']}/100",
                        "Change": f"{item['previous_risk_level']} -> {item['proposed_risk_level']}",
                        "Status": item["status"],
                        "Assessed by": item["assessed_by"],
                        "Decided by": item["decided_by"] or "-",
                        "Notes": item["decision_notes"] or "-",
                    }
                )
            st.dataframe(pd.DataFrame(hist_rows), hide_index=True)


from security_tab import render_security_tab

with tabs[6]:
    render_security_tab(
        assets, user, role, can_approve, api_get, api_send, plain, short_time
    )


from red_team_tab import render_red_team_tab

with tabs[7]:
    render_red_team_tab(
        assets, user, role, can_approve, api_get, api_send, plain, short_time
    )


from monitoring_tab import render_monitoring_tab

with tabs[8]:
    render_monitoring_tab(
        assets, user, role, can_approve, api_get, api_send, plain, short_time
    )
