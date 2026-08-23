"""Workday Connector extension declaration and tenant-scoped credential storage.

Workday API availability is tenant-, product- and security-domain-specific. The
connector therefore stores one explicitly configured tenant connection at a time
and handlers must capability-check a resource before treating it as available.
"""
from __future__ import annotations

import json

from imperal_sdk import ChatExtension, Extension

ext = Extension(
    "workday-connector",
    version="0.1.0",
    display_name="Workday",
    description=(
        "Connect your own Workday tenant through a tenant-authorized REST OAuth "
        "client or optional Workday Web Services credentials. Inspect allowed "
        "resources, workers, organizations, reports and business-process events; "
        "run explicit approved actions and safe operational summaries."
    ),
    icon="icon.svg",
    capabilities=["workday:read", "workday:write"],
    actions_explicit=True,
    system=False,
)

chat = ChatExtension(
    ext,
    tool_name="workday",
    description=(
        "Workday Connector — capability-aware, tenant-scoped Workday REST and "
        "optional WWS operations for approved HR, organization, business-process, "
        "reporting and operational workflows."
    ),
)

ext.secret(
    "workday_connections",
    "JSON list of connected Workday tenants and encrypted credentials. Managed only through connect_workday and disconnect_workday.",
    required=True,
    write_mode="both",
    max_bytes=65536,
    rotation_hint_days=90,
)(lambda: None)


@ext.health_check
async def health_check(ctx) -> dict:
    """Report local connection readiness without contacting Workday."""
    raw = await ctx.secrets.get("workday_connections")
    try:
        count = len(json.loads(raw)) if raw else 0
    except (TypeError, ValueError):
        count = 0
    return {
        "healthy": True,
        "detail": f"{count} Workday tenant connection(s) saved." if count else "Not connected yet — run connect_workday.",
    }


@ext.on_install
async def on_install(ctx) -> None:
    """Record the expected first-install state without contacting Workday."""
    await ctx.log(
        "Workday Connector installed — awaiting a tenant-authorized REST OAuth "
        "or Workday Web Services connection through connect_workday."
    )
