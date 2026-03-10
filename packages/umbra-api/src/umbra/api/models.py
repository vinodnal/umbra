"""Pydantic response models for the Umbra API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class TransportStatusModel(BaseModel):
    name: str
    status: str
    bytes_sent: int = 0
    bytes_received: int = 0
    latency_ms: float | None = None
    connected_at: float | None = None


class TransportDetailModel(BaseModel):
    """Extended transport info including enabled state and live stats."""

    name: str
    description: str = ""
    installed: bool = True
    enabled: bool = True
    status: str = "inactive"
    bytes_sent: int = 0
    bytes_received: int = 0
    latency_ms: float | None = None
    connected_at: float | None = None
    config: dict[str, Any] = {}


class TransportConfigRequest(BaseModel):
    """Request body for updating a transport's config fields."""

    config: dict[str, Any]


class ConfigUpdateRequest(BaseModel):
    """Request body for updating the full config (raw TOML)."""

    raw: str


class TunnelStatusResponse(BaseModel):
    state: str
    mode: str = "server"  # "server" | "client"
    uptime: str | None = None
    active_sessions: int = 0
    active_streams: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    transports: list[TransportStatusModel] = []
    # Client-only fields (None / 0 when mode == "server")
    socks_listen: str | None = None
    http_listen: str | None = None
    reconnect_attempts: int = 0
    server_peer_key_b64: str | None = None


class SessionModel(BaseModel):
    session_id: str
    client_fingerprint: str
    transport: str
    remote_addr: str
    active_streams: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    uptime: float = 0.0


class StatsResponse(BaseModel):
    state: str
    uptime_seconds: float = 0.0
    total_sessions: int = 0
    active_sessions: int = 0
    active_streams: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    bytes_sent_human: str = "0 B"
    bytes_received_human: str = "0 B"


class TransportInfoModel(BaseModel):
    name: str
    description: str = ""
    installed: bool = True
    enabled: bool = True


class LogEntry(BaseModel):
    timestamp: str = ""
    level: str = "info"
    message: str
    event: str = ""
    logger: str = ""
    extra: dict[str, object] = {}


class LogsResponse(BaseModel):
    logs: list[LogEntry] = []
    total: int = 0


class TransportFieldSchema(BaseModel):
    """Schema description of a single transport config field."""

    type: str  # "string" | "boolean" | "integer" | "number" | "array" | "object"
    title: str = ""
    description: str = ""
    default: Any = None
    enum: list[Any] | None = None
    pattern: str | None = None
    minimum: float | None = None
    maximum: float | None = None
    required: bool = False
    sensitive: bool = False  # Password-like fields that should be masked in the UI


class TransportSchemaResponse(BaseModel):
    """Full config schema for a transport — drives form generation in the UI."""

    name: str
    fields: dict[str, TransportFieldSchema] = {}


class ConfigFieldSchema(BaseModel):
    """Schema description of a single top-level config field."""

    type: str  # "string" | "boolean" | "integer" | "number" | "array" | "object"
    title: str = ""
    description: str = ""
    default: Any = None
    enum: list[Any] | None = None
    pattern: str | None = None
    minimum: float | None = None
    maximum: float | None = None
    required: bool = False
    hot_reload: bool = False  # Can be changed without a full daemon restart
    sensitive: bool = False


class ConfigSectionSchema(BaseModel):
    """Schema for one top-level config section (general, client, server, etc.)."""

    section: str
    title: str = ""
    description: str = ""
    fields: dict[str, ConfigFieldSchema] = {}
    requires_restart: bool = True


class FullConfigSchemaResponse(BaseModel):
    """Schema for all core config sections — drives the config form UI."""

    sections: dict[str, ConfigSectionSchema] = {}


class ConfigSectionUpdateRequest(BaseModel):
    """Partial update for one config section — only provided keys are changed."""

    data: dict[str, Any]


class ConfigSectionResponse(BaseModel):
    """One config section: current values + field schema for UI form rendering."""

    section: str
    data: dict[str, Any]
    schema_: ConfigSectionSchema = ConfigSectionSchema(section="")

    model_config = {"populate_by_name": True}


class ErrorResponse(BaseModel):
    error: str
    message: str


class OkResponse(BaseModel):
    ok: bool = True
    message: str = "OK"


class KeyInfoResponse(BaseModel):
    public_key: str
    public_key_b64: str = ""
    fingerprint: str
    key_type: str = "X25519"
    allowed_clients: list[str] = []
    b64: str = ""  # deprecated alias for public_key_b64


class ValidateConfigResponse(BaseModel):
    valid: bool
    message: str = ""


class ConfigResponse(BaseModel):
    mode: str
    socks_listen: str | None = None
    server_listen: str | None = None
    transports: list[str] = []
    raw: str = ""
    sections: dict[str, Any] = {}
