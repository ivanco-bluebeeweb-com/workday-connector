"""Pydantic input contracts and SDL result entities for Workday Connector."""
from __future__ import annotations

from typing import Literal

from imperal_sdk import sdl
from pydantic import BaseModel, Field, field_validator


class NoParams(BaseModel):
    pass


class ConnectionRefParams(BaseModel):
    connection_id: str = Field("", description="Optional saved Workday connection ID. Omit to use the first connected tenant.")


class ConnectWorkdayParams(BaseModel):
    label: str = Field("", description="Friendly tenant label, e.g. 'Acme Production'.")
    api_mode: Literal["rest_oauth", "wws"] = Field("rest_oauth", description="Connection mode: REST OAuth client credentials or Workday Web Services (WWS).")
    api_base_url: str = Field("", description="HTTPS Workday REST API base URL supplied by the tenant administrator. Required for REST OAuth mode.")
    token_url: str = Field("", description="HTTPS OAuth token URL supplied by the Workday tenant administrator. Required for REST OAuth mode.")
    client_id: str = Field("", description="OAuth client ID for the tenant-authorized Workday API client.")
    client_secret: str = Field("", description="OAuth client secret for the tenant-authorized Workday API client.")
    scope: str = Field("", description="Optional OAuth scopes exactly configured for the tenant client.")
    probe_resource_path: str = Field("", description="Optional safe relative REST path to verify after token retrieval, e.g. '/workers'.")
    wws_base_url: str = Field("", description="HTTPS Workday Web Services base URL. Required for WWS mode.")
    wws_username: str = Field("", description="Integration System User name for WWS mode.")
    wws_password: str = Field("", description="Integration System User password for WWS mode.")

    @field_validator("api_base_url", "token_url", "wws_base_url")
    @classmethod
    def strip_urls(cls, value: str) -> str:
        return value.strip()


class DisconnectWorkdayParams(ConnectionRefParams):
    connection_id: str = Field(..., description="Saved Workday connection ID to remove from Imperal.")


class CapabilityProbeParams(ConnectionRefParams):
    resource_paths: list[str] = Field(default_factory=list, max_length=25, description="Optional safe relative REST paths to probe. Empty checks only saved connection readiness.")


class RestResourceParams(ConnectionRefParams):
    resource_path: str = Field(..., description="Tenant-approved relative REST resource path, e.g. '/workers'.")
    query: dict[str, str] = Field(default_factory=dict, description="Optional scalar query parameters for the Workday resource.")


class GetRestRecordParams(RestResourceParams):
    record_id: str = Field(..., description="Record identifier appended to the approved resource path.")


class CreateRestRecordParams(RestResourceParams):
    data: dict = Field(..., description="JSON body accepted by this tenant's Workday resource schema.")


class UpdateRestRecordParams(GetRestRecordParams):
    data: dict = Field(..., description="JSON fields to update. Omitted fields are not changed.")


class DeleteRestRecordParams(GetRestRecordParams):
    pass


class ListWorkersParams(ConnectionRefParams):
    resource_path: str = Field("/workers", description="Tenant-confirmed Workers collection path. Default is '/workers'; change it if this tenant uses another documented path.")
    query: str = Field("", description="Optional tenant-supported worker search/filter expression.")
    limit: int = Field(50, ge=1, le=200, description="Maximum worker records to return (1–200).")


class ListOrganizationsParams(ConnectionRefParams):
    resource_path: str = Field("/organizations", description="Tenant-confirmed organizations collection path. Default is '/organizations'.")
    limit: int = Field(50, ge=1, le=200, description="Maximum organization records to return (1–200).")


class ListBusinessProcessEventsParams(ConnectionRefParams):
    resource_path: str = Field("/business-process-events", description="Tenant-confirmed Business Process events collection path.")
    status: str = Field("", description="Optional tenant-supported event status filter, e.g. 'pending'.")
    limit: int = Field(100, ge=1, le=200, description="Maximum events to return (1–200).")


class GetBusinessProcessEventParams(ConnectionRefParams):
    resource_path: str = Field("/business-process-events", description="Tenant-confirmed Business Process event collection path.")
    event_id: str = Field(..., description="Explicit Workday Business Process event identifier.")


class ExecuteBusinessProcessActionParams(GetBusinessProcessEventParams):
    action: Literal["approve", "deny", "send_back", "reassign", "submit"] = Field(..., description="Explicit Workday action. It must be available for this exact event in the tenant.")
    comment: str = Field("", max_length=4000, description="Optional human rationale recorded with the Workday action.")
    assignee_id: str = Field("", description="Required only for a reassign action when the tenant schema requires an assignee.")
    action_path: str = Field("", description="Optional tenant-confirmed relative action path. If empty, the connector uses '/{event_id}/actions/{action}'.")


class RunWorkdayReportParams(ConnectionRefParams):
    report_path: str = Field(..., description="Tenant-approved relative REST or RaaS report path.")
    query: dict[str, str] = Field(default_factory=dict, description="Optional report parameters accepted by the tenant.")
    max_rows: int = Field(200, ge=1, le=1000, description="Maximum rows retained in Imperal response (1–1000).")


class InvokeWwsOperationParams(ConnectionRefParams):
    service_path: str = Field(..., description="Relative tenant-confirmed WWS service/version path.")
    xml_body: str = Field(..., min_length=1, max_length=250000, description="Complete SOAP XML request body for the approved WWS operation (max 250 KB).")
    soap_action: str = Field("", max_length=500, description="Optional SOAPAction header required by the WWS operation.")


class BulkWorkdayItem(BaseModel):
    record_id: str = Field(..., description="Explicit target record ID.")
    data: dict = Field(..., description="JSON patch data for this record.")


class BulkUpdateWorkdayRecordsParams(RestResourceParams):
    items: list[BulkWorkdayItem] = Field(..., min_length=1, max_length=100, description="1–100 explicit records to update. Each result is returned separately.")


class AuditWorkdayAccessParams(ConnectionRefParams):
    resource_paths: list[str] = Field(default_factory=lambda: ["/workers", "/organizations", "/business-process-events"], max_length=25, description="Safe relative paths to assess. Defaults are common Workday concepts and remain tenant-verified.")


class PendingApprovalQueueParams(ListBusinessProcessEventsParams):
    status: str = Field("pending", description="Tenant-supported status filter for pending/manual-review Business Process events.")


class WorkerCompletenessParams(ListWorkersParams):
    required_fields: list[str] = Field(default_factory=lambda: ["id", "name"], max_length=20, description="Non-sensitive field names expected on each returned worker. Do not use compensation, banking, government ID, or medical fields.")


class OrgChangeSummaryParams(ListOrganizationsParams):
    changed_since: str = Field("", description="Optional tenant-supported ISO 8601 changed-since filter.")


class WorkdayConnection(sdl.Entity):
    id: str = ""
    title: str = ""
    label: str = ""
    api_mode: str = ""
    api_base_url: str = ""
    connected: bool = False
    detail: str = ""


class ConnectionList(sdl.Entity):
    id: str = ""
    title: str = ""
    connections: list[WorkdayConnection] = Field(default_factory=list)


class DeleteResult(sdl.Entity):
    title: str = ""
    deleted: bool = False
    id: str = ""


class Capability(sdl.Entity):
    id: str = ""
    title: str = ""
    resource_path: str = ""
    available: bool = False
    status_code: int = 0
    detail: str = ""


class CapabilityReport(sdl.Entity):
    id: str = ""
    title: str = ""
    connection_id: str = ""
    api_mode: str = ""
    capabilities: list[Capability] = Field(default_factory=list)


class WorkdayRecord(sdl.Entity):
    id: str = ""
    title: str = ""
    resource_path: str = ""
    fields: dict = Field(default_factory=dict)


class WorkdayRecordList(sdl.Entity):
    id: str = ""
    title: str = ""
    resource_path: str = ""
    items: list[WorkdayRecord] = Field(default_factory=list)
    total: int = 0


class BusinessProcessEvent(WorkdayRecord):
    status: str = ""
    available_actions: list[str] = Field(default_factory=list)


class BusinessProcessEventList(sdl.Entity):
    id: str = ""
    title: str = ""
    items: list[BusinessProcessEvent] = Field(default_factory=list)
    total: int = 0


class ActionOutcome(sdl.Entity):
    id: str = ""
    title: str = ""
    success: bool = False
    detail: str = ""
    fields: dict = Field(default_factory=dict)


class ApprovalQueue(sdl.Entity):
    id: str = ""
    title: str = ""
    items: list[BusinessProcessEvent] = Field(default_factory=list)
    total: int = 0


class AccessAudit(sdl.Entity):
    id: str = ""
    title: str = ""
    connection_id: str = ""
    checks: list[Capability] = Field(default_factory=list)
    available_count: int = 0
    unavailable_count: int = 0


class WorkerCompletenessRow(sdl.Entity):
    id: str = ""
    title: str = ""
    missing_fields: list[str] = Field(default_factory=list)


class WorkerCompletenessReport(sdl.Entity):
    id: str = ""
    title: str = ""
    scanned: int = 0
    incomplete: list[WorkerCompletenessRow] = Field(default_factory=list)


class OrgChangeSummary(sdl.Entity):
    id: str = ""
    title: str = ""
    total: int = 0
    items: list[WorkdayRecord] = Field(default_factory=list)


class WwsOperationResult(sdl.Entity):
    id: str = ""
    title: str = ""
    service_path: str = ""
    response: str = ""
