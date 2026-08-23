# Workday Connector — Connector Discovery

**Discovery date:** 2026-08-23  
**Status:** Tier 1–3 scope decided. Vlad explicitly requested maximum functionality, so this release includes Tier 1 + Tier 2 + Tier 3 under the availability and permissions of each connected Workday tenant.

---

## 1. Target service and evidence

Workday is an enterprise cloud platform spanning Human Capital Management (HCM), Recruiting, Time Tracking, Absence, Payroll, Financial Management, Procurement, reporting and business-process orchestration. It is not one universally identical public API: the resources, URLs, security domains and enabled products vary per tenant.

This connector is deliberately tenant-scoped and capability-aware. It does not promise access to a Workday product merely because the tenant is connected. Every operation must return a clear access or availability result when the tenant has not enabled a required product/API/security domain.

Official sources discovered on 2026-08-23:

- `https://developer.workday.com/documentation/zwx1518028675482` — Workday REST APIs.
- `https://developer.workday.com/documentation/dan1370797986071/ConceptWorkdayRESTAPISecurity` — REST API security.
- `https://developer.workday.com/documentation/dan1370797991225/ReferenceWorkers` — Workers REST reference.
- `https://developer.workday.com/documentation/GUID-6b063b57-9d85-474b-99b0-734d714652fd-enHYPHENus/RESTAPIsinAppsandIntegrations` — REST APIs in apps and integrations.
- `https://developer.workday.com/documentation/mme1550783814394/ManageBusinessProcessEvents` — Business Process Events REST.
- `https://developer.workday.com/documentation/GUID-4b87e483-baa5-4a2a-b6df-73a5d5278259-enHYPHENus/ExtendBusinessProcessEventRESTAPI` — extending Business Process Events REST.

The developer documentation was discoverable but its individual pages were JavaScript/challenge protected during this discovery session. Statements below are therefore constrained to search-confirmed official page titles and architecture, plus well-established tenant-specific behavior; endpoint paths are never assumed without tenant capability discovery.

## 2. Critical integration facts

1. **Multiple API surfaces must not be conflated.** Workday provides tenant-scoped REST/Graph APIs and Workday Web Services (WWS/SOAP). A connected tenant may expose one, both, or distinct subsets. The connector records API mode per connection.
2. **OAuth 2.0 applies to modern REST/Graph access.** A tenant must configure its own API client/authorization policy and security permissions. The connector uses BYOK client credentials and does not broker a shared Workday authorization.
3. **Workday Web Services use tenant URLs and Integration System User (ISU) credentials/security groups.** WWS service availability and operations vary with tenant version/configuration. SOAP support is opt-in and explicitly labelled as WWS.
4. **Permissions are domain-level and least-privilege.** A successful token does not prove access to Workers, Recruiting, Absence, Time Tracking, Payroll or Finance. Capability probing must not alter data and must report missing scope separately from invalid credentials.
5. **Workers and Business Process Events are official REST concepts.** They form the safe first operational slice: read workforce data and surface/act on approval events only where the tenant authorizes it.
6. **Human-resource, payroll and financial data are sensitive.** Bulk changes require explicit ID lists, bounded sizes, per-record result reporting, and fail-closed behavior. The connector never exposes secrets and never treats a missing data domain as an empty successful result.
7. **The exact REST catalog is tenant/release dependent.** Generic resource support is implemented only through capability-checked collection/action identifiers. The connector offers an API catalog inspection action before advanced operations.

## 3. Capability map

| Domain | Native capability | Direction | Delivery treatment |
|---|---|---:|---|
| Connection & access | OAuth client credentials, WWS ISU mode, capability probe | Both | Tier 1 |
| People / Workers | workers, employment, organizations, positions | Ingress / Both when allowed | Tier 1 |
| Organizations | supervisory organizations, companies, cost centers | Ingress / Both when allowed | Tier 1 |
| Business Process | events, tasks, approvals, send-back/reassign/submit where tenant enables it | Both | Tier 1 |
| Recruiting | job requisitions, candidates, applications, interviews | Both when enabled | Tier 2 |
| Time Tracking | workers, time blocks, time calculations | Both when enabled | Tier 2 |
| Absence | leave balances, requests, approvals | Both when enabled | Tier 2 |
| Compensation / Payroll | compensation and payroll information | Ingress; controlled write only if discovered | Tier 2 |
| Financial Management | companies, suppliers, customers, invoices, journals, reports | Both when enabled | Tier 2 |
| Procurement | requisitions, purchase orders, suppliers | Both when enabled | Tier 2 |
| Reporting | custom reports / RaaS and approved report exports | Ingress | Tier 2 |
| Events / integrations | outbound callback registrations where tenant supports them | Both | Tier 2 |
| Imperal operational reports | access audit, approval queue, worker/org health, safe bulk executor | Both | Tier 3 |

## 4. Tier 1 — essential, complete user path

1. `connect_workday`, `disconnect_workday`, `list_connections`, `get_workday_capabilities`.
2. Generic, tenant-verified REST collection operations: list/get/create/update records for allowed resource paths. This preserves correctness across tenant-specific APIs instead of hardcoding fictional universal endpoints.
3. Workers and organizations read/search through a named resource path after capability confirmation.
4. Business Process event list/get and controlled action submission (`approve`, `deny`, `send_back`, `reassign`, `submit`) only when an action is returned as available by Workday.
5. `get_pending_approval_queue` and `audit_workday_access` as Imperal value-adds.

## 5. Tier 2 — maximum available Workday coverage

- Recruiting, Absence, Time Tracking, Compensation, Payroll, Financial Management, Procurement and reporting resources through discovered REST catalog entries.
- Workday Web Services generic SOAP service calls for tenant-supported services, with explicit service/version/operation naming and bounded XML payloads.
- RaaS/custom report retrieval when the tenant grants the report endpoint.
- Safe batch reads and controlled batch changes across explicit records.
- API capability inventory and permission diagnostics.
- Event/callback configuration only where the tenant exposes that feature.

## 6. Tier 3 — Imperal efficiency layer

- `audit_workday_access`: account-wide API, domain and recent-action health summary.
- `get_pending_approval_queue`: normalized, priority-sorted Business Process approvals across discovered event sources.
- `get_worker_completeness_report`: flags workers missing selected non-sensitive profile fields chosen by the tenant.
- `get_org_change_summary`: aggregates recently changed organization/worker records from an approved report or resource.
- `bulk_update_workday_records`: bounded explicit-ID batch executor; continues after individual failures and returns every outcome.
- `run_workday_report`: normalized report wrapper with capped rows and safe export metadata.

## 7. Explicit exclusions and safety boundaries

- No unsupported claim that every Workday tenant exposes the same resources.
- No browser automation of the Workday UI.
- No password collection for a human Workday account in OAuth mode.
- No blind payroll, compensation, banking or mass personnel mutation. Such writes require an explicit resource/action discovered from the tenant and explicit records from the caller.
- No automatic approval of business processes: a user must name the event/action; a returned available action is necessary but not sufficient for execution.

## 8. Scope decision

Vlad’s request — “maximum form with all available functions” — is the standing choice for **Tier 1 + Tier 2 + Tier 3**. Where Workday product licensing, tenant configuration or security makes a function unavailable, the connector will expose that as a concrete capability limitation rather than silently substitute behavior.
