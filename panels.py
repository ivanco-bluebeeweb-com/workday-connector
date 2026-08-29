"""Workday Connector panel UI, aligned with UI_INTERFACE_STANDARD.md.

The left sidebar contains plain stacked content only: no card containers, all
form controls have visible labels, and App settings is the last element. Setup
instructions live solely in the help dialog and are not duplicated in the form.
"""
from __future__ import annotations

from imperal_sdk import ui

from app import ext
import handlers as h


def _settings_button() -> ui.UINode:
    return ui.Button(
        "App settings", variant="secondary", size="sm", full_width=True,
        icon="settings", on_click=ui.Call("__panel__workday_settings"),
    )


def _field(label: str, node: ui.UINode) -> ui.UINode:
    return ui.Stack(direction="v", gap=1, align="stretch", children=[
        ui.Text(label, variant="caption"), node,
    ])


def _connection_rows(connections: list[dict]) -> ui.UINode:
    if not connections:
        return ui.Text("No Workday tenants connected yet.", variant="caption")
    children: list[ui.UINode] = []
    for index, connection in enumerate(connections):
        if index:
            children.append(ui.Divider())
        label = connection.get("label") or connection.get("api_base_url") or connection.get("wws_base_url", "")
        children.append(ui.Stack(direction="v", gap=1, align="start", children=[
            ui.Text(label, variant="body"),
            ui.Text(f"Mode: {connection.get('api_mode', '')}", variant="caption"),
        ]))
    return ui.Stack(direction="v", gap=2, align="stretch", children=children)


def _connect_form() -> ui.UINode:
    return ui.Stack(direction="v", gap=3, align="stretch", children=[
        ui.Button("How do I set this up?", variant="ghost", size="sm", icon="HelpCircle",
                  on_click=ui.Call("__panel__workday_connect_help")),
        ui.Form(action="connect_workday", submit_label="Verify and connect", children=[
            _field("Tenant label (optional)", ui.Input(param_name="label", placeholder="e.g. Acme production tenant")),
            _field("Connection mode", ui.Select(param_name="api_mode", options=[
                {"label": "REST OAuth client credentials", "value": "rest_oauth"},
                {"label": "Workday Web Services (WWS)", "value": "wws"},
            ], value="rest_oauth")),
            _field("REST API base URL", ui.Input(param_name="api_base_url", placeholder="https://tenant.example.workday.com/api/...")),
            _field("OAuth token URL", ui.Input(param_name="token_url", placeholder="https://tenant.example.workday.com/oauth2/token")),
            _field("OAuth client ID", ui.Input(param_name="client_id", placeholder="Client ID created by your Workday administrator")),
            _field("OAuth client secret", ui.Password(param_name="client_secret", placeholder="Secret for that tenant-authorized OAuth client")),
            _field("OAuth scope (optional)", ui.Input(param_name="scope", placeholder="Exact scope configured for this Workday client")),
            _field("Safe REST probe path (optional)", ui.Input(param_name="probe_resource_path", placeholder="e.g. /workers")),
            _field("WWS base URL", ui.Input(param_name="wws_base_url", placeholder="https://tenant.example.workday.com/ccx/service")),
            _field("WWS Integration System User", ui.Input(param_name="wws_username", placeholder="Integration System User name")),
            _field("WWS password", ui.Password(param_name="wws_password", placeholder="Password for the Integration System User")),
        ]),
    ])


@ext.panel("workday_connect", slot="left", title="Workday", icon="🟦", default_width=340, min_width=280, max_width=460)
async def workday_connect_panel(ctx, **kwargs) -> ui.UINode:
    connections = await h._load_connections(ctx)
    return ui.Stack(direction="v", gap=4, align="stretch", children=[
        ui.Header(text="Workday", level=2, subtitle="Tenant-authorized HR and business-process operations"),
        ui.Text("Connected tenants", variant="subtitle"),
        _connection_rows(connections),
        ui.Divider(),
        ui.Button("View access & approvals", variant="primary", size="sm", full_width=True,
                  icon="ShieldCheck", on_click=ui.Call("__panel__workday_center")),
        ui.Divider(),
        _connect_form(),
        ui.Divider(),
        _settings_button(),
    ])


@ext.panel("workday_connect_help", slot="center", title="How to connect Workday", center_overlay=True)
async def workday_connect_help(ctx, **kwargs) -> ui.UINode:
    return ui.Dialog(
        title="How to connect Workday",
        content=ui.Stack(direction="v", gap=3, children=[
            ui.Text("1. Ask your Workday administrator which integration surface your tenant enables: REST OAuth or Workday Web Services (WWS)."),
            ui.Text("2. For REST, obtain the tenant-approved HTTPS API base URL, OAuth token URL, client ID, client secret, and optional configured scope."),
            ui.Text("3. For WWS, obtain the HTTPS service base URL and an Integration System User with the needed domain security policies."),
            ui.Text("4. Connect with one mode at a time. The connector verifies REST credentials immediately; WWS endpoints are validated before storage and each explicit service call verifies its own permissions."),
            ui.Alert(title="Tenant-specific availability", message="Workday products, routes, service versions and security domains differ by tenant. After connection, use capability checks before relying on a resource.", type="warning"),
        ]),
        confirm_label="", cancel_label="Close",
    )


@ext.panel("workday_center", slot="center", title="Workday", icon="🟦", center_overlay=True)
async def workday_center_panel(ctx, **kwargs) -> ui.UINode:
    """Post-connect main screen: a tenant access audit plus the pending
    Business Process approval queue -- gives a real operational picture
    instead of the previous empty placeholder."""
    connections = await h._load_connections(ctx)
    if not connections:
        return ui.Empty(message="Connect a Workday tenant from the sidebar to see it here.", icon="🟦")

    from schemas import AuditWorkdayAccessParams, PendingApprovalQueueParams

    conn_id = connections[0].get("id", "")
    body: list[ui.UINode] = [ui.Text("Access audit", variant="subtitle")]
    audit_result = await h.audit_workday_access(ctx, AuditWorkdayAccessParams(connection_id=conn_id))
    if audit_result.success and audit_result.data:
        r = audit_result.data
        body.append(ui.Stats(children=[
            ui.Stat(label="Accessible", value=str(r.available_count)),
            ui.Stat(label="Unavailable", value=str(r.unavailable_count)),
        ]))
        for c in r.checks:
            color = "green" if c.available else "red"
            body.append(ui.Stack(direction="h", gap=2, align="center", children=[
                ui.Badge(label="OK" if c.available else "BLOCKED", color=color),
                ui.Text(c.resource_path, variant="body"),
                ui.Text(c.detail, variant="caption"),
            ]))
    else:
        body.append(ui.Text("Could not run the access audit.", variant="caption"))

    body.append(ui.Divider())
    body.append(ui.Text("Pending approvals", variant="subtitle"))
    queue_result = await h.get_pending_approval_queue(ctx, PendingApprovalQueueParams(connection_id=conn_id))
    if queue_result.success and queue_result.data and queue_result.data.items:
        for item in queue_result.data.items[:20]:
            body.append(ui.Stack(direction="h", gap=2, align="center", children=[
                ui.Badge(label=item.status or "pending", color="yellow"),
                ui.Text(item.title or item.id, variant="body"),
            ]))
    else:
        body.append(ui.Text("No pending approvals found.", variant="caption"))

    return ui.Stack(direction="v", gap=3, align="stretch", children=body)
