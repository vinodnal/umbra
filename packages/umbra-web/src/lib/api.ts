/**
 * Umbra API client for the web dashboard.
 * Communicates with the Umbra REST API (proxied via /api/umbra/*).
 */

const API_BASE = '/api/umbra/v1';

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });

  if (!res.ok) {
    const msg = await res.text().catch(() => res.statusText);
    throw new Error(`API ${res.status}: ${msg}`);
  }

  return res.json() as Promise<T>;
}

// ── Types ────────────────────────────────────────────────────────────────────

export interface TransportStatus {
  name: string;
  status: string;
  bytes_sent: number;
  bytes_received: number;
  latency_ms: number | null;
  connected_at: number | null;
}

export interface TunnelStatus {
  state: string;
  uptime: string | null;
  active_sessions: number;
  active_streams: number;
  bytes_sent: number;
  bytes_received: number;
  transports: TransportStatus[];
}

export interface Session {
  session_id: string;
  client_fingerprint: string;
  transport: string;
  remote_addr: string;
  active_streams: number;
  bytes_sent: number;
  bytes_received: number;
  uptime: number;
}

export interface Transport {
  name: string;
  description: string;
  installed: boolean;
}

export interface LogEntry {
  timestamp: string;
  level: string;
  source?: string;
  logger?: string;
  message: string;
  event: string;
  extra: Record<string, unknown>;
}

export interface Stats {
  state: string;
  uptime_seconds: number;
  total_sessions: number;
  active_sessions: number;
  active_streams: number;
  bytes_sent: number;
  bytes_received: number;
  bytes_sent_human: string;
  bytes_received_human: string;
}

export interface Config {
  mode: string;
  socks_listen: string | null;
  server_listen: string | null;
  transports: string[];
  raw: string;
  sections: Record<string, Record<string, unknown>>;
}

export interface PublicKeyInfo {
  public_key: string;
  public_key_b64: string;
  fingerprint: string;
  key_type: string;
  allowed_clients: string[];
  b64: string;
}

// ── API methods ──────────────────────────────────────────────────────────────

export const api = {
  status: () => apiFetch<TunnelStatus>('/status'),
  stats: () => apiFetch<Stats>('/stats'),
  sessions: () => apiFetch<Session[]>('/sessions'),
  transports: () => apiFetch<Transport[]>('/transports'),
  logs: async (n = 100, level?: string, source?: string): Promise<LogEntry[]> => {
    const params = new URLSearchParams({ n: String(n) });
    if (level && level !== 'all') params.set('level', level);
    if (source) params.set('source', source);
    const res = await apiFetch<{ logs: LogEntry[]; total: number } | LogEntry[]>(`/logs?${params.toString()}`);
    return Array.isArray(res) ? res : (res.logs ?? []);
  },
  config: () => apiFetch<Config>('/config'),
  validateConfig: () =>
    apiFetch<{ valid: boolean; message?: string }>('/config/validate', { method: 'POST' }),
  publicKey: () => apiFetch<PublicKeyInfo>('/keys/public'),
  start: () => apiFetch<{ ok: boolean; message: string }>('/start', { method: 'POST' }),
  stop: () => apiFetch<{ ok: boolean; message: string }>('/stop', { method: 'POST' }),
  disconnectSession: (sessionId: string) =>
    apiFetch<{ ok: boolean; message: string }>(
      `/sessions/${encodeURIComponent(sessionId)}/disconnect`,
      { method: 'POST' },
    ),
  health: () => fetch('/api/umbra/../health').then((r) => r.json() as Promise<Record<string, unknown>>),
};

// ── WebSocket event stream ────────────────────────────────────────────────────

export function connectEventStream(
  onEvent: (event: Record<string, unknown>) => void,
  onClose?: () => void,
): () => void {
  const wsUrl =
    (window.location.protocol === 'https:' ? 'wss://' : 'ws://') +
    window.location.host +
    '/api/umbra/../ws/events';

  const ws = new WebSocket(wsUrl);

  ws.addEventListener('message', (e) => {
    try {
      onEvent(JSON.parse(e.data as string) as Record<string, unknown>);
    } catch {
      // ignore non-JSON
    }
  });

  ws.addEventListener('close', () => onClose?.());

  return () => ws.close();
}
