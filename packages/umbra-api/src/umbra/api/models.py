"""Pydantic response models for the Umbra API."""

from __future__ import annotations

from pydantic import BaseModel


class TransportStatusModel(BaseModel):
    name: str
    status: str
    bytes_sent: int = 0
    bytes_received: int = 0
    latency_ms: float | None = None
    connected_at: float | None = None


class TunnelStatusResponse(BaseModel):
    state: str
    uptime: str | None = None
    active_sessions: int = 0
    active_streams: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    transports: list[TransportStatusModel] = []


class SessionModel(BaseModel):
    session_id: str
    client_fingerprint: str
    transport: str
    remote_addr: str
    active_streams: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    uptime: float = 0.0


class ErrorResponse(BaseModel):
    error: str
    message: str


class OkResponse(BaseModel):
    ok: bool = True
    message: str = "OK"


class KeyInfoResponse(BaseModel):
    public_key: str
    fingerprint: str
    b64: str


class ConfigResponse(BaseModel):
    mode: str
    socks_listen: str | None = None
    server_listen: str | None = None
    transports: list[str] = []
