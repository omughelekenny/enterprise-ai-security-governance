# Aegis AI Governance: guided tour

This is a short tour of the dashboard for anyone running Aegis on their own machine. Each role sees different controls, so try it as an analyst, an approver and an admin. The README explains how the lab accounts are set up.

1. Overview. Every AI system and its risk level in one place.
2. Approval queue, as an approver. Open a critical-risk system. It can only be approved with conditions, and the decision is saved under your login with a written reason.
3. Approval queue, as an admin. There is no decision form. An admin cannot approve anything.
4. AI advisor. The human rating sits next to the AI suggestion. The local model only advises, and a rules engine takes over if the model is not available.
5. Governance. The gaps report shows systems with nobody accountable, systems with no active policy, and policies overdue for review. Only an approver can activate a policy.
6. Compliance, first as an analyst and then as an approver. Open NIST AI RMF, requirement MAP 1. An analyst can record a gap but cannot say a requirement is met. Only an active policy can be evidence for met, and a refusal is written to the audit log.
7. Risk intelligence, Security and Red teaming. Risk scoring, security assessments based on the OWASP Top 10 for LLM Applications, and red team exercises with MITRE ATLAS cases.
8. Monitoring. Runtime security alerts. Closing a critical alert needs an approver and written notes.
9. Audit log, as an admin. A record of who did what, including refused and denied actions. Try the filter on approval_refused.
10. Splunk. Search index=aegis sourcetype="aegis:audit" action="login_failed". A failed login in Aegis shows up there after the database commit succeeds.

For step 10, type a made-up username with a wrong password on the sign-in screen. Never type a real password into the username box.
