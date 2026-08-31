"""Chat functions for the capability-aware Workday Connector."""
from __future__ import annotations

import json
import uuid
from typing import Any

from imperal_sdk import ActionResult

import workday_client as wc
from app import chat
from schemas import (
    AccessAudit, AuditWorkdayAccessParams, ActionOutcome, ApprovalQueue,
    BusinessProcessEvent, BusinessProcessEventList, BulkUpdateWorkdayRecordsParams,
    Capability, CapabilityProbeParams, CapabilityReport, ConnectWorkdayParams,
    ConnectionList, ConnectionRefParams, CreateRestRecordParams, DeleteResult,
    DeleteRestRecordParams, ExecuteBusinessProcessActionParams, GetBusinessProcessEventParams,
    GetRestRecordParams, InvokeWwsOperationParams, ListBusinessProcessEventsParams,
    ListOrganizationsParams, ListWorkersParams, NoParams, OrgChangeSummary,
    OrgChangeSummaryParams, RestResourceParams, RunWorkdayReportParams,
    UpdateRestRecordParams, WorkdayConnection, WorkdayRecord, WorkdayRecordList,
    WorkerCompletenessParams, WorkerCompletenessReport, WorkerCompletenessRow,
    WwsOperationResult,
)

_SECRET_NAME = "workday_connections"


async def _load_connections(ctx) -> list[dict]:
    raw = await ctx.secrets.get(_SECRET_NAME)
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return items if isinstance(items, list) else []


async def _save_connections(ctx, connections: list[dict]) -> None:
    await ctx.secrets.set(_SECRET_NAME, json.dumps(connections))


async def _resolve_connection(ctx, connection_id: str = "") -> dict | None:
    connections = await _load_connections(ctx)
    if not connections:
        return None
    if not connection_id:
        return connections[0]
    return next((item for item in connections if item.get("id") == connection_id), None)


async def _connection_or_error(ctx, connection_id: str = ""):
    connection = await _resolve_connection(ctx, connection_id)
    if connection is None:
        return None, ActionResult.error(wc.fail(wc.WORKDAY_CONNECTION_MISSING)["error"], code=wc.WORKDAY_CONNECTION_MISSING)
    return connection, None


def _connection_entity(connection: dict) -> WorkdayConnection:
    return WorkdayConnection(
        id=connection.get("id", ""),
        title=connection.get("label") or connection.get("api_base_url") or connection.get("wws_base_url", ""),
        label=connection.get("label", ""),
        api_mode=connection.get("api_mode", ""),
        api_base_url=connection.get("api_base_url", "") or connection.get("wws_base_url", ""),
        connected=True,
    )


def _record(resource_path: str, item: Any, fallback_id: str = "") -> WorkdayRecord:
    fields = item if isinstance(item, dict) else {"value": item}
    record_id = str(fields.get("id") or fields.get("ID") or fields.get("wid") or fallback_id)
    title = str(fields.get("name") or fields.get("displayName") or fields.get("descriptor") or record_id or "Workday record")
    return WorkdayRecord(id=record_id, title=title, resource_path=resource_path, fields=fields)


def _items_from_body(body: Any) -> list[Any]:
    if isinstance(body, list):
        return body
    if not isinstance(body, dict):
        return []
    for key in ("data", "items", "results", "workers", "events", "records"):
        value = body.get(key)
        if isinstance(value, list):
            return value
    return []


async def _rest(ctx, connection: dict, method: str, resource_path: str, *, params: dict | None = None, json_body: dict | None = None, action: str = "") -> Any:
    if connection.get("api_mode") != "rest_oauth":
        raise wc.ClientFail(wc.fail(wc.WORKDAY_RESOURCE_UNAVAILABLE, "this connection is configured for WWS, not REST"))
    return await wc.rest_request(ctx, connection, method, resource_path, params=params, json=json_body, action=action)


@chat.function("connect_workday", "Connect a Workday tenant through REST OAuth client credentials or Workday Web Services (WWS), after validating the configured HTTPS endpoint and credentials.", action_type="write", chain_callable=True, data_model=WorkdayConnection, event="workday-connector.connect_workday", effects=["workday.provider.connected"])
async def connect_workday(ctx, params: ConnectWorkdayParams) -> ActionResult:
    """Imperal action: connect_workday."""
    if params.api_mode == "rest_oauth":
        if not all((params.api_base_url, params.token_url, params.client_id, params.client_secret)):
            return ActionResult.error("REST OAuth mode requires API base URL, token URL, client ID, and client secret.", code="WORKDAY_MISSING_REST_FIELDS")
        record = {"api_mode": params.api_mode, "api_base_url": params.api_base_url, "token_url": params.token_url, "client_id": params.client_id, "client_secret": params.client_secret, "scope": params.scope}
        try:
            await wc.get_access_token(ctx, record)
            if params.probe_resource_path:
                await wc.rest_request(ctx, record, "get", params.probe_resource_path, action="verify configured probe resource")
        except wc.ClientFail as exc:
            return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    else:
        if not all((params.wws_base_url, params.wws_username, params.wws_password)):
            return ActionResult.error("WWS mode requires Web Services base URL, Integration System User name, and password.", code="WORKDAY_MISSING_WWS_FIELDS")
        try:
            wc.validate_base_url(params.wws_base_url)
        except wc.ClientFail as exc:
            return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"])
        record = {"api_mode": params.api_mode, "wws_base_url": params.wws_base_url, "wws_username": params.wws_username, "wws_password": params.wws_password}

    record.update({"id": str(uuid.uuid4()), "label": params.label})
    connections = await _load_connections(ctx)
    connections.append(record)
    await _save_connections(ctx, connections)
    return ActionResult.success(data=_connection_entity(record), summary="Workday tenant connection was verified and saved.")


@chat.function("disconnect_workday", "Disconnect one Workday tenant: deletes only the credentials saved in Imperal. Nothing is changed in Workday.", action_type="write", chain_callable=True, data_model=DeleteResult, event="workday-connector.disconnect_workday", effects=["workday.provider.disconnected"])
async def disconnect_workday(ctx, params: ConnectionRefParams) -> ActionResult:
    """Imperal action: disconnect_workday."""
    if not params.connection_id:
        return ActionResult.error("Choose the saved Workday connection to disconnect.", code="WORKDAY_CONNECTION_ID_REQUIRED")
    existing = await _load_connections(ctx)
    remaining = [item for item in existing if item.get("id") != params.connection_id]
    if len(remaining) == len(existing):
        return ActionResult.error("That Workday connection was not found.", code="WORKDAY_CONNECTION_NOT_FOUND")
    await _save_connections(ctx, remaining)
    return ActionResult.success(data=DeleteResult(deleted=True, id=params.connection_id), summary="Workday credentials were removed from Imperal.")


@chat.function("list_connections", "List saved Workday tenant connections without exposing OAuth or WWS credentials.", action_type="read", chain_callable=True, data_model=ConnectionList, event="workday-connector.list_connections")
async def list_connections(ctx, params: NoParams) -> ActionResult:
    """Imperal action: list_connections."""
    return ActionResult.success(data=ConnectionList(connections=[_connection_entity(item) for item in await _load_connections(ctx)]), summary="Connections listed.")


@chat.function("get_workday_capabilities", "Probe allowed tenant REST resource paths without changing Workday. Use this after connection to distinguish a denied or unavailable domain from an empty result.", action_type="read", chain_callable=True, data_model=CapabilityReport, event="workday-connector.get_workday_capabilities")
async def get_workday_capabilities(ctx, params: CapabilityProbeParams) -> ActionResult:
    """Imperal action: get_workday_capabilities."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    paths = params.resource_paths or []
    checks: list[Capability] = []
    if connection.get("api_mode") != "rest_oauth":
        return ActionResult.success(data=CapabilityReport(title="WWS connection readiness", connection_id=connection["id"], api_mode="wws", capabilities=[Capability(resource_path="WWS", available=True, detail="WWS is configured; invoke an explicit discovered service operation to test access.")]), summary="Workday capabilities retrieved.")
    for path in paths:
        try:
            await _rest(ctx, connection, "get", path, params={"limit": 1}, action="probe capability")
            checks.append(Capability(resource_path=path, available=True, status_code=200, detail="Accessible"))
        except wc.ClientFail as exc:
            checks.append(Capability(resource_path=path, available=False, detail=exc.payload["error"]))
    return ActionResult.success(data=CapabilityReport(title="Workday REST capability check", connection_id=connection["id"], api_mode="rest_oauth", capabilities=checks), summary="Workday capabilities retrieved.")


@chat.function("list_workday_records", "List records from one tenant-approved Workday REST resource path. Use get_workday_capabilities first when the resource has not been verified.", action_type="read", chain_callable=True, data_model=WorkdayRecordList, event="workday-connector.list_workday_records")
async def list_workday_records(ctx, params: RestResourceParams) -> ActionResult:
    """Imperal action: list_workday_records."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    try:
        body = await _rest(ctx, connection, "get", params.resource_path, params=params.query, action="list Workday records")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    items = _items_from_body(body)
    return ActionResult.success(data=WorkdayRecordList(title=f"{len(items)} Workday record(s)", resource_path=params.resource_path, items=[_record(params.resource_path, item) for item in items], total=len(items)), summary="Workday records listed.")


@chat.function("get_workday_record", "Read one record from a tenant-approved Workday REST resource path.", action_type="read", chain_callable=True, data_model=WorkdayRecord, event="workday-connector.get_workday_record")
async def get_workday_record(ctx, params: GetRestRecordParams) -> ActionResult:
    """Imperal action: get_workday_record."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    try:
        body = await _rest(ctx, connection, "get", f"{params.resource_path.rstrip('/')}/{params.record_id}", params=params.query, action="get Workday record")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"])
    return ActionResult.success(data=_record(params.resource_path, body, params.record_id), summary="Workday record retrieved.")


async def _write_record(ctx, params, method: str, action: str) -> ActionResult:
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    path = params.resource_path
    if hasattr(params, "record_id"):
        path = f"{path.rstrip('/')}/{params.record_id}"
    try:
        body = await _rest(ctx, connection, method, path, json_body=getattr(params, "data", None), action=action)
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    return ActionResult.success(data=_record(params.resource_path, body, getattr(params, "record_id", "")), summary=f"Workday {action} completed.")


@chat.function("create_workday_record", "Create one record in a tenant-approved Workday REST resource. Provide only a resource path and JSON shape documented for your tenant.", action_type="write", chain_callable=True, data_model=WorkdayRecord, event="workday-connector.create_workday_record", effects=["workday.record.created"])
async def create_workday_record(ctx, params: CreateRestRecordParams) -> ActionResult:
    """Imperal action: create_workday_record."""
    return await _write_record(ctx, params, "post", "record creation")


@chat.function("update_workday_record", "Update selected fields of one Workday record in a tenant-approved REST resource.", action_type="write", chain_callable=True, data_model=WorkdayRecord, event="workday-connector.update_workday_record", effects=["workday.record.updated"])
async def update_workday_record(ctx, params: UpdateRestRecordParams) -> ActionResult:
    """Imperal action: update_workday_record."""
    return await _write_record(ctx, params, "patch", "record update")


@chat.function("delete_workday_record", "Permanently delete one Workday record only where the tenant-approved REST resource supports deletion.", action_type="write", chain_callable=True, data_model=DeleteResult, event="workday-connector.delete_workday_record", effects=["workday.record.deleted"])
async def delete_workday_record(ctx, params: DeleteRestRecordParams) -> ActionResult:
    """Imperal action: delete_workday_record."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    try:
        await _rest(ctx, connection, "delete", f"{params.resource_path.rstrip('/')}/{params.record_id}", action="record deletion")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"])
    return ActionResult.success(data=DeleteResult(deleted=True, id=params.record_id), summary="Workday record deletion completed.")

async def _list_named(ctx, params, title: str) -> ActionResult:
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    query = {"limit": params.limit}
    if hasattr(params, "query") and params.query:
        query["query"] = params.query
    if hasattr(params, "status") and params.status:
        query["status"] = params.status
    try:
        body = await _rest(ctx, connection, "get", params.resource_path, params=query, action=f"list {title}")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    return ActionResult.success(data=WorkdayRecordList(
        title=f"{len(_items_from_body(body))} {title}", resource_path=params.resource_path,
        items=[_record(params.resource_path, row) for row in _items_from_body(body)], total=len(_items_from_body(body)),
    ), summary=" list named done.")


@chat.function("list_workers", "List Workers from the tenant-confirmed Workers REST collection. Supports tenant-specific filtering without assuming a universal Workday URL.", action_type="read", chain_callable=True, data_model=WorkdayRecordList, event="workday-connector.list_workers")
async def list_workers(ctx, params: ListWorkersParams) -> ActionResult:
    """Imperal action: list_workers."""
    return await _list_named(ctx, params, "worker(s)")


@chat.function("list_organizations", "List organizations from the tenant-confirmed Workday REST collection.", action_type="read", chain_callable=True, data_model=WorkdayRecordList, event="workday-connector.list_organizations")
async def list_organizations(ctx, params: ListOrganizationsParams) -> ActionResult:
    """Imperal action: list_organizations."""
    return await _list_named(ctx, params, "organization(s)")


@chat.function("list_business_process_events", "List Workday Business Process events, optionally filtered by a tenant-supported status such as pending.", action_type="read", chain_callable=True, data_model=BusinessProcessEventList, event="workday-connector.list_business_process_events")
async def list_business_process_events(ctx, params: ListBusinessProcessEventsParams) -> ActionResult:
    """Imperal action: list_business_process_events."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    try:
        body = await _rest(ctx, connection, "get", params.resource_path, params={"limit": params.limit, "status": params.status}, action="list Business Process events")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    events = []
    for row in _items_from_body(body):
        record = _record(params.resource_path, row)
        fields = record.fields
        raw_actions = fields.get("availableActions") or fields.get("available_actions") or []
        events.append(BusinessProcessEvent(id=record.id, title=record.title, resource_path=params.resource_path, fields=fields, status=str(fields.get("status", "")), available_actions=[str(x) for x in raw_actions if isinstance(raw_actions, list)]))
    return ActionResult.success(data=BusinessProcessEventList(title=f"{len(events)} Business Process event(s)", items=events, total=len(events)), summary="Business process events listed.")


@chat.function("get_business_process_event", "Read one Workday Business Process event, including its tenant-returned available actions.", action_type="read", chain_callable=True, data_model=BusinessProcessEvent, event="workday-connector.get_business_process_event")
async def get_business_process_event(ctx, params: GetBusinessProcessEventParams) -> ActionResult:
    """Imperal action: get_business_process_event."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    try:
        body = await _rest(ctx, connection, "get", f"{params.resource_path.rstrip('/')}/{params.event_id}", action="get Business Process event")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"])
    record = _record(params.resource_path, body, params.event_id)
    raw_actions = record.fields.get("availableActions") or record.fields.get("available_actions") or []
    return ActionResult.success(data=BusinessProcessEvent(id=record.id, title=record.title, resource_path=params.resource_path, fields=record.fields, status=str(record.fields.get("status", "")), available_actions=[str(x) for x in raw_actions if isinstance(raw_actions, list)]), summary="Business process event retrieved.")


@chat.function("execute_business_process_action", "Execute one explicit Workday Business Process action (approve, deny, send back, reassign, submit). The event must expose that action as available first.", action_type="write", chain_callable=True, data_model=ActionOutcome, event="workday-connector.execute_business_process_action", effects=["workday.business_process.actioned"])
async def execute_business_process_action(ctx, params: ExecuteBusinessProcessActionParams) -> ActionResult:
    """Imperal action: execute_business_process_action."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    try:
        event_body = await _rest(ctx, connection, "get", f"{params.resource_path.rstrip('/')}/{params.event_id}", action="verify Business Process action")
        available = event_body.get("availableActions") or event_body.get("available_actions") or [] if isinstance(event_body, dict) else []
        if params.action not in available:
            return ActionResult.error("That action is not currently available for this Workday event.", code="WORKDAY_ACTION_NOT_AVAILABLE")
        action_path = params.action_path or f"{params.resource_path.rstrip('/')}/{params.event_id}/actions/{params.action}"
        body = await _rest(ctx, connection, "post", action_path, json_body={"comment": params.comment, "assigneeId": params.assignee_id}, action=f"Business Process {params.action}")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    return ActionResult.success(data=ActionOutcome(id=params.event_id, title=params.action, success=True, detail="Workday action completed.", fields=body if isinstance(body, dict) else {}), summary=f"Workday Business Process action '{params.action}' completed.")

@chat.function("invoke_workday_wws_operation", "Invoke one tenant-confirmed Workday Web Services SOAP operation with an explicit bounded XML payload. This connector does not infer service names or XML contracts.", action_type="write", chain_callable=True, data_model=WwsOperationResult, event="workday-connector.invoke_workday_wws_operation", effects=["workday.wws.operation_invoked"])
async def invoke_workday_wws_operation(ctx, params: InvokeWwsOperationParams) -> ActionResult:
    """Imperal action: invoke_workday_wws_operation."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    if connection.get("api_mode") != "wws":
        return ActionResult.error("This connection uses REST OAuth. Connect a WWS tenant to invoke SOAP operations.", code="WORKDAY_WWS_CONNECTION_REQUIRED")
    try:
        response = await wc.wws_request(ctx, connection, params.service_path, params.xml_body, params.soap_action)
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    return ActionResult.success(data=WwsOperationResult(title="Workday Web Services operation completed", service_path=params.service_path, response=response), summary="Workday Web Services operation completed.")


@chat.function("run_workday_report", "Run a tenant-approved Workday REST or RaaS report path and return normalized rows, capped to a safe requested maximum.", action_type="read", chain_callable=True, data_model=WorkdayRecordList, event="workday-connector.run_workday_report")
async def run_workday_report(ctx, params: RunWorkdayReportParams) -> ActionResult:
    """Imperal action: run_workday_report."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    try:
        body = await _rest(ctx, connection, "get", params.report_path, params=params.query, action="run Workday report")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    rows = _items_from_body(body)[:params.max_rows]
    return ActionResult.success(data=WorkdayRecordList(title=f"{len(rows)} Workday report row(s)", resource_path=params.report_path, items=[_record(params.report_path, row) for row in rows], total=len(rows)), summary="Workday report run requested.")


@chat.function("audit_workday_access", "Build a non-destructive access audit across explicitly named tenant resource paths, showing which domains are accessible, denied or unavailable.", action_type="read", chain_callable=True, data_model=AccessAudit, event="workday-connector.audit_workday_access")
async def audit_workday_access(ctx, params: AuditWorkdayAccessParams) -> ActionResult:
    """Imperal action: audit_workday_access."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    checks: list[Capability] = []
    if connection.get("api_mode") != "rest_oauth":
        checks.append(Capability(resource_path="WWS", available=True, detail="WWS endpoint configured; probe specific confirmed WWS services with invoke_workday_wws_operation."))
    else:
        for path in params.resource_paths:
            try:
                await _rest(ctx, connection, "get", path, params={"limit": 1}, action="audit Workday access")
                checks.append(Capability(resource_path=path, available=True, status_code=200, detail="Accessible"))
            except wc.ClientFail as exc:
                checks.append(Capability(resource_path=path, available=False, detail=exc.payload["error"]))
    available = sum(1 for item in checks if item.available)
    return ActionResult.success(data=AccessAudit(title="Workday access audit", connection_id=connection["id"], checks=checks, available_count=available, unavailable_count=len(checks) - available), summary="Workday access audit ready.")


@chat.function("get_pending_approval_queue", "Build a normalized queue of pending Workday Business Process events from a tenant-confirmed event resource. No approval is taken by this read-only action.", action_type="read", chain_callable=True, data_model=ApprovalQueue, event="workday-connector.get_pending_approval_queue")
async def get_pending_approval_queue(ctx, params: ListBusinessProcessEventsParams) -> ActionResult:
    """Imperal action: get_pending_approval_queue."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    try:
        body = await _rest(ctx, connection, "get", params.resource_path, params={"limit": params.limit, "status": params.status or "pending"}, action="get pending approval queue")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    events = []
    for row in _items_from_body(body):
        record = _record(params.resource_path, row)
        raw_actions = record.fields.get("availableActions") or record.fields.get("available_actions") or []
        events.append(BusinessProcessEvent(id=record.id, title=record.title, resource_path=params.resource_path, fields=record.fields, status=str(record.fields.get("status", "")), available_actions=[str(value) for value in raw_actions if isinstance(raw_actions, list)]))
    return ActionResult.success(data=ApprovalQueue(title=f"{len(events)} pending Workday approval(s)", items=events, total=len(events)), summary="Pending approval queue retrieved.")


@chat.function("get_worker_completeness_report", "Flag returned worker records missing tenant-chosen non-sensitive profile fields. Never use this for compensation, banking, government ID or medical data.", action_type="read", chain_callable=True, data_model=WorkerCompletenessReport, event="workday-connector.get_worker_completeness_report")
async def get_worker_completeness_report(ctx, params: WorkerCompletenessParams) -> ActionResult:
    """Imperal action: get_worker_completeness_report."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    try:
        body = await _rest(ctx, connection, "get", params.resource_path, params={"limit": params.limit, "query": params.query} if params.query else {"limit": params.limit}, action="get worker completeness report")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    incomplete = []
    rows = [_record(params.resource_path, row) for row in _items_from_body(body)]
    for item in rows:
        missing = [name for name in params.required_fields if item.fields.get(name) in (None, "", [], {})]
        if missing:
            incomplete.append(WorkerCompletenessRow(id=item.id, title=item.title, missing_fields=missing))
    return ActionResult.success(data=WorkerCompletenessReport(title="Worker completeness report", scanned=len(rows), incomplete=incomplete), summary="Worker completeness report retrieved.")


@chat.function("get_org_change_summary", "Summarize organization records from a tenant-confirmed collection, optionally using its supported changed-since filter.", action_type="read", chain_callable=True, data_model=OrgChangeSummary, event="workday-connector.get_org_change_summary")
async def get_org_change_summary(ctx, params: OrgChangeSummaryParams) -> ActionResult:
    """Imperal action: get_org_change_summary."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    query = {"limit": params.limit}
    if params.changed_since:
        query["changedSince"] = params.changed_since
    try:
        body = await _rest(ctx, connection, "get", params.resource_path, params=query, action="get organization change summary")
    except wc.ClientFail as exc:
        return ActionResult.error(exc.payload["error"], code=exc.payload["error_code"], retryable=exc.payload.get("retryable", False))
    rows = _items_from_body(body)
    return ActionResult.success(data=OrgChangeSummary(title=f"{len(rows)} organization record(s)", total=len(rows), items=[_record(params.resource_path, row) for row in rows]), summary="Org change summary retrieved.")


@chat.function("bulk_update_workday_records", "Update 1–100 explicit Workday records in the same tenant-approved REST resource. Continues after individual failures and returns every outcome.", action_type="write", chain_callable=True, data_model=WorkdayRecordList, event="workday-connector.bulk_update_workday_records", effects=["workday.records.bulk_updated"])
async def bulk_update_workday_records(ctx, params: BulkUpdateWorkdayRecordsParams) -> ActionResult:
    """Imperal action: bulk_update_workday_records."""
    connection, err = await _connection_or_error(ctx, params.connection_id)
    if err:
        return err
    outcomes: list[WorkdayRecord] = []
    failed = 0
    for item in params.items:
        try:
            body = await _rest(ctx, connection, "patch", f"{params.resource_path.rstrip('/')}/{item.record_id}", json_body=item.data, action="bulk update Workday record")
            record = _record(params.resource_path, body, item.record_id)
            record.fields["success"] = True
            outcomes.append(record)
        except wc.ClientFail as exc:
            failed += 1
            outcomes.append(WorkdayRecord(id=item.record_id, title=item.record_id, resource_path=params.resource_path, fields={"success": False, "error": exc.payload["error"], "error_code": exc.payload["error_code"]}))
    success = len(outcomes) - failed
    return ActionResult.success(data=WorkdayRecordList(title=f"Bulk update: {success} succeeded, {failed} failed", resource_path=params.resource_path, items=outcomes, total=len(outcomes)), summary=f"Workday bulk update completed: {success} succeeded, {failed} failed.")
