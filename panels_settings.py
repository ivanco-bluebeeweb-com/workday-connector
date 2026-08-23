"""Workday Connector App settings center panel.

Connection setup guidance lives exclusively in workday_connect_help. This panel
contains current connection state and destructive disconnect actions only.
"""
from __future__ import annotations

from imperal_sdk import ui

from app import ext
import handlers as h


def _connection_row(connection: dict) -> ui.UINode:
    label = connection.get("label") or connection.get("api_base_url") or connection.get("wws_base_url", "")
    return ui.Stack(direction="v", gap=1, align="start", children=[
        ui.Text(label, variant="body"),
        ui.Text(f"Mode: {connection.get('api_mode', '')}", variant="caption"),
        ui.Button(
            "Disconnect", variant="danger", size="sm",
            on_click=ui.Call("disconnect_workday", {"connection_id": connection.get("id", "")}),
        ),
    ])


@ext.panel("workday_settings", slot="center", title="Workday settings", icon="settings", center_overlay=True)
async def workday_settings_panel(ctx, **kwargs) -> ui.UINode:
    connections = await h._load_connections(ctx)
    if not connections:
        return ui.Stack(direction="v", gap=2, align="start", children=[
            ui.Header(text="App settings", level=2, subtitle="Manage saved Workday tenants"),
            ui.Text("No Workday tenants are connected yet.", variant="caption"),
        ])
    rows: list[ui.UINode] = [
        ui.Header(text="App settings", level=2, subtitle="Manage saved Workday tenants"),
        ui.Text("Connections", variant="subtitle"),
    ]
    for index, connection in enumerate(connections):
        if index:
            rows.append(ui.Divider())
        rows.append(_connection_row(connection))
    return ui.Stack(direction="v", gap=3, align="start", children=rows)
