# Workday Connector — Preparation

**Status:** Discovery and architecture complete; implementation planned.  
**Product owner:** vlad@bluebeeweb.com  
**Prepared:** 2026-08-23, v0.1  
**Vikunja task:** #2332 — `[App Development] Workday Connector` in BBW Imperal Apps.

---

## 1. Application passport

**Marketplace name:** Workday  
**Internal ID:** `workday-connector`  
**Purpose:** Connect an organization’s own Workday tenant to Imperal for tenant-authorized workforce, organization, recruiting, time/absence, business-process and report operations. It combines native Workday API actions with safe operational summaries, approval queues, capability diagnostics and explicit-record bulk execution.

**Why now:** Imperal already covers generic automation and several operational SaaS systems, but needs a direct enterprise HCM/finance-system connector. Workday is the system of record in many large organizations; context-aware operations over its tenant data remove manual switching between HR/operations queues without replacing human approval.

## 2. Problem in human terms

When an HR operations lead, recruiter, manager or enterprise IT team needs to find a worker state, answer an approval queue, inspect an organization, reconcile a time/absence situation, or retrieve an approved operational report, they often navigate several Workday views and security-dependent flows. The result is slow triage, fragmented visibility and a higher chance of acting without the right context.

This connector gives an authorized Imperal user one controlled interface to read allowed tenant data, execute explicitly selected actions, and receive normalized operational summaries. It does **not** turn Workday into an unsupervised automation target.

## 3. Users, jobs and authority

| Role | Job to be done | Allowed connector posture |
|---|---|---|
| HR/People Operations | Find and review workforce and organization data; manage approved operational changes | Read by default; tenant-authorized writes on explicit records |
| Recruiter / Talent Operations | Review requisitions, candidates and recruiting process state | Read and explicit tenant-authorized actions |
| Manager / Approver | Triage assigned Business Process events | Read queue; explicitly execute an available action on a named event |
| Finance / Payroll Operations | Retrieve permitted reports and process context | Read by default; sensitive writes only after explicit record/action input |
| Workday Integration Admin | Configure tenant API client/security and validate capabilities | Connect, diagnose, rotate/disconnect credentials |

Workday itself remains the authorization authority. The connector never grants a permission absent from the connected tenant.

## 4. Primary scenario and human decision points

**Primary P0 flow:**

`integration admin configures a least-privilege Workday API client → connects Workday tenant → connector verifies credentials and probes non-destructive capabilities → manager opens Pending approval queue → chooses one named event → reviews available actions → explicitly chooses approve/deny/send-back/reassign → Workday records the action → connector returns a normalized result and refreshes UI.`

- **Happy path:** tenant grants Workers and Business Process access; queue and action are returned.
- **Missing access:** connector reports the specific unavailable domain instead of showing an empty queue.
- **Blocked state:** API client is valid but a resource/action is not enabled; capability record shows it as unavailable.
- **Recovery:** admin adjusts Workday security/client policy, reconnects or reruns capability check.
- **Human decision:** approval, denial, reassignment, personnel/financial write and bulk execution always stay with the named user who initiated the action.

## 5. Value and measurable outcome

Expected value:

- Less time switching through Workday pages for approved operational reads.
- A normalized, tenant-authorized approval queue with explicit actions.
- Earlier discovery of API/security gaps during setup.
- Controlled batch execution with per-record outcomes rather than hidden partial results.

Success indicators:

1. A tenant connection clearly identifies valid credentials versus unavailable domains.
2. A permitted manager can retrieve and act on an approval queue without manual endpoint construction.
3. Every bulk run returns a result for every explicit record.
4. Sensitive-domain access denials are intelligible and non-destructive.
5. No credentials or secret XML/JSON appear in outputs or audit summaries.

## 6. Scope and boundaries

### Included in this maximum scope

- Connection lifecycle for REST OAuth 2.0 and optional WWS/SOAP mode.
- Capability discovery and connection/access health.
- Generic tenant-authorized REST resource list/get/create/update/delete and safe report retrieval.
- Workers, organizations, recruiting, time, absence, business-process and finance/payroll entry points through discovered resources.
- WWS operation invocation only when the caller supplies a discovered service/version/operation and bounded XML body.
- Approval queues, capability audit, worker-completeness/report summaries and explicit batch executor.

### Not claimed or automated

- Universal endpoint names, product modules, reports or business-process definitions across all tenants.
- Workday UI/browser automation.
- Password-based login collection for OAuth REST mode.
- Automatic approval of events or automatic mass HR/payroll/financial action.
- Legal, payroll, tax, compensation or employment decisions.

## 7. Data, privacy and integrations

**Integration status:** Workday REST/Graph and WWS are `available but tenant-specific`; exact resources remain `unverified until connection`. No other integration is required for P0.

The connector stores only connection metadata and the credentials needed to call the user’s tenant in Imperal secrets, scoped to the current Imperal account. It does not persist worker, candidate, payroll or report bodies. Tool responses are bounded and must omit secret fields. `api_base_url` is constrained to HTTPS and validated before use; arbitrary remote URLs are not fetched.

## 8. P0: minimal finished useful path

P0 is a capability-aware approval workflow:

- Save a REST client-credentials connection.
- Verify a token and a non-destructive resource/capability request.
- List connection and access capabilities.
- Retrieve a Business Process event or normalized pending queue only where tenant access exists.
- Execute one explicitly named available action on one explicit event.
- Provide clear error/recovery guidance.

**Acceptance criteria:** connection succeeds only after a live token check; no-connection and denied-domain states are distinct; the queue does not masquerade as empty if inaccessible; selected actions are explicit; UI updates after connection/disconnection.

## 9. Imperal panel UX map

### Left sidebar — `workday_connect`

- **Entry:** open Workday app.
- **Disconnected:** visible labelled REST connection form and one help-modal button; no duplicated setup instructions; last sidebar element is exactly one secondary **App settings** button.
- **Connected:** connection label and a compact capability snapshot; no credential values.
- **Blocked:** clear “connected, but domain unavailable” status.
- **Primary action:** verify and connect.

### Center — `workday_center`

- **Default:** connection/readiness summary and next valid actions.
- **Pending queue detail:** if panel navigation later opens a specific event, it includes `← Back to pending approvals` and reloads the parent queue.
- **Result:** readable action outcome and availability state, never raw secret/error payload.

### Settings — `workday_settings`

- Connection inventory and destructive disconnect actions only. Setup instructions remain in the help modal, not duplicated here.

Every input has a visible label and contextual placeholder. Sidebar sections use `ui.Stack` and `ui.Divider`, never decorative wrapper cards. Forms stretch to sidebar width.

## 10. Safety, approvals and audit trail

- Read operations are allowed when tenant access permits.
- Writes require explicit parameters that identify the resource/action; generic write never invents a target.
- `execute_business_process_action` validates an explicit event ID and action name; it does not select or infer an action.
- `bulk_execute_workday_actions` accepts a bounded list of explicit items and returns one outcome per item.
- Disconnect removes only Imperal-stored credentials; it changes nothing in Workday.
- Sensitive endpoints use exactly the configured HTTPS tenant base URL and send credentials only there.
- Connection capability/audit output stores no tokens, client secrets, passwords or full sensitive bodies.

## 11. Discovery and validation plan

Before expanding beyond portable generic capability actions, validate with a volunteer Workday tenant admin:

1. Which APIs (REST/Graph/WWS/RaaS) and product domains are licensed/enabled?
2. Which least-privilege security groups are acceptable for Workers and Business Process reads/actions?
3. Which report is safe as a pilot RaaS/custom report?
4. Which business-process event and action can be tested in a non-production/sandbox tenant?
5. Can HR operations complete the P0 flow without needing hidden Workday context?

Use non-production or de-identified data for scenario testing. A tenant-specific API catalog is generated from successful capability calls, never fabricated from public documentation.

## 12. Implementation slices and live criteria

| Slice | Problem / flow | Panel location | Dependencies | Tests | Live criterion | Status |
|---|---|---|---|---|---|---|
| S1 | Connection and capability check | Left + settings | OAuth REST client | import, validation, invalid/denied responses | tenant proves token and shows capability state | planned |
| S2 | Portable generic REST and report access | Chat + center | S1, permitted resources | schema/client tests, output caps | approved resource is listed/read safely | planned |
| S3 | Business Process queue/action | Chat + center | S1, BP permission | action safety scenarios | named test event action completes in sandbox | planned |
| S4 | WWS operation bridge | Chat | WWS ISU + endpoint | XML/allowlist/size tests | read-only WWS operation succeeds | planned |
| S5 | Value-add audit and explicit bulk | Chat + center | S1–S3 | partial-failure/idempotency tests | every record gets an outcome | planned |

### Roadmap after P0

| Priority | Slice | Entry condition |
|---|---|---|
| P1 | Tenant-specific typed Worker/Recruiting/Absence/Time adapters | One pilot tenant confirms the specific resource schemas and at least 10 repeated operations need typed shortcuts. |
| P2 | Inbound Workday event delivery | Workday tenant exposes a supported outbound event/callback path and a pilot needs near-real-time rather than pull-based operations. |
| P3 | Cross-app workflow templates | Two installed Imperal apps share a demonstrated, approved workflow with Workday as a source or destination. |

## 13. Implementation architecture

- `app.py`: extension declaration, secret registration, health check.
- `workday_client.py`: HTTPS base validation, OAuth token exchange, generic REST verbs, WWS SOAP post, consistent error mapping and bounded response handling.
- `schemas.py`: typed Pydantic parameter models plus SDL entities for every chat action.
- `handlers.py`: connection lifecycle, capabilities, generic REST/resources/reports, business-process actions, WWS bridge and Tier 3 aggregations.
- `panels.py` / `panels_settings.py`: UI-standard-compliant connection/capability/settings surfaces.
- `tool-prices.json`: every action priced on `{0,8,16,20,40,60}` before review.

## 14. Release gate

Do not publish until import, `imperal validate .`, post-audit and scenario tests are clean. If Workday tenant access is the only live blocker, document it in task #2332 and leave the app unpublished; code validation and pricing still proceed. A completed release requires a repository commit/push, platform deployment, pricing verification and Marketplace review submission in that order.
