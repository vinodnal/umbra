/**
 * Umbra API client for the web dashboard.
 *
 * URL resolution order (highest priority first):
 *  1. localStorage('umbra_api_url') — runtime endpoint switcher (dev / admin)
 *  2. NEXT_PUBLIC_UMBRA_API_URL env var — build-time default
 *  3. Relative /api/umbra — proxied through Next.js rewrites (prod default)
 */

import { logger } from '@/lib/logger';
import { API_REQUEST_TIMEOUT_MS } from '@/lib/constants';

/**
 * Returns the API v1 base URL to use for all REST calls.
 * Call this dynamically (not once at module load) so localStorage changes are
 * picked up without a page reload.
 */
export function getApiBase(): string {
  if (typeof window !== 'undefined') {
    const override = window.localStorage.getItem('umbra_api_url');
    if (override) {
      try {
        const parsed = new URL(override);
        if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
          return parsed.origin + '/api/v1';
        }
      } catch { /* invalid URL — fall through */ }
    }
  }
  const envUrl = process.env.NEXT_PUBLIC_UMBRA_API_URL;
  if (envUrl) return envUrl.replace(/\/+$/, '') + '/api/v1';
  return '/api/umbra/v1'; // default: proxied through Next.js rewrites
}

/**
 * Returns the WebSocket URL for the /ws/events stream.
 * Always points directly at the backend (Next.js rewrites don't proxy WS).
 */
export function getWsUrl(): string {
  if (typeof window === 'undefined') return 'ws://localhost:8081/ws/events';

  const override = window.localStorage.getItem('umbra_api_url');
  if (override) {
    try {
      const parsed = new URL(override);
      if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
        const wsProto = parsed.protocol === 'https:' ? 'wss:' : 'ws:';
        return `${wsProto}//${parsed.host}/ws/events`;
      }
    } catch { /* invalid URL — fall through */ }
  }
  const wsEnv = process.env.NEXT_PUBLIC_UMBRA_WS_URL;
  if (wsEnv) return wsEnv;
  const apiEnv = process.env.NEXT_PUBLIC_UMBRA_API_URL;
  if (apiEnv) {
    return apiEnv.replace(/^https?/, (p) => (p === 'https' ? 'wss' : 'ws')).replace(/\/+$/, '') + '/ws/events';
  }
  return (window.location.protocol === 'https:' ? 'wss://' : 'ws://') + window.location.host + '/ws/events';
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), API_REQUEST_TIMEOUT_MS);
  const url = `${getApiBase()}${path}`;

  try {
    const res = await fetch(url, {
      headers: { 'Content-Type': 'application/json' },
      signal: controller.signal,
      ...init,
    });

    if (!res.ok) {
      const msg = await res.text().catch(() => res.statusText);
      const err = new Error(`API ${res.status}: ${msg}`);
      logger.warn('api', `Request failed: ${path}`, { status: res.status, message: msg });
      throw err;
    }

    logger.debug('api', `OK ${path}`, { status: res.status });
    return res.json() as Promise<T>;
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') {
      logger.error('api', `Request timed out: ${path}`, { timeoutMs: API_REQUEST_TIMEOUT_MS });
      throw new Error(`Request timed out after ${API_REQUEST_TIMEOUT_MS / 1000}s`);
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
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
  mode: string; // "server" | "client"
  uptime: string | null;
  active_sessions: number;
  active_streams: number;
  bytes_sent: number;
  bytes_received: number;
  transports: TransportStatus[];
  // Client-only fields (null / 0 when mode === "server")
  socks_listen: string | null;
  http_listen: string | null;
  reconnect_attempts: number;
  server_peer_key_b64: string | null;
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
  enabled: boolean;
}

export interface TransportDetail {
  name: string;
  description: string;
  installed: boolean;
  enabled: boolean;
  status: string;
  bytes_sent: number;
  bytes_received: number;
  latency_ms: number | null;
  connected_at: number | null;
  config: Record<string, unknown>;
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

export interface TransportFieldSchema {
  type: string; // "string" | "boolean" | "integer" | "number" | "array" | "object"
  title: string;
  description: string;
  default: unknown;
  enum: unknown[] | null;
  pattern: string | null;
  minimum: number | null;
  maximum: number | null;
  required: boolean;
  sensitive: boolean;
}

export interface TransportSchema {
  name: string;
  /** Map of field name → schema descriptor. */
  fields: Record<string, TransportFieldSchema>;
}

export interface ConfigFieldSchema {
  type: string;
  title: string;
  description: string;
  default: unknown;
  enum: unknown[] | null;
  pattern: string | null;
  minimum: number | null;
  maximum: number | null;
  required: boolean;
  hot_reload: boolean; // true ⟹ can apply via POST /config/reload (no restart needed)
  sensitive: boolean;
}

export interface ConfigSectionSchema {
  section: string;
  title: string;
  description: string;
  fields: Record<string, ConfigFieldSchema>;
  requires_restart: boolean;
}

export interface FullConfigSchema {
  sections: Record<string, ConfigSectionSchema>;
}

export interface ConfigSectionResponse {
  section: string;
  data: Record<string, unknown>;
  schema_: ConfigSectionSchema;
}

// ── API methods ──────────────────────────────────────────────────────────────

export const api = {
  status: () => apiFetch<TunnelStatus>('/status'),
  stats: () => apiFetch<Stats>('/stats'),
  sessions: () => apiFetch<Session[]>('/sessions'),
  transports: () => apiFetch<Transport[]>('/transports'),
  transportDetail: (name: string) => apiFetch<TransportDetail>(`/transports/${encodeURIComponent(name)}`),
  enableTransport: (name: string) =>
    apiFetch<{ ok: boolean; message: string }>(`/transports/${encodeURIComponent(name)}/enable`, { method: 'POST' }),
  disableTransport: (name: string) =>
    apiFetch<{ ok: boolean; message: string }>(`/transports/${encodeURIComponent(name)}/disable`, { method: 'POST' }),
  restartTransport: (name: string) =>
    apiFetch<{ ok: boolean; message: string }>(`/transports/${encodeURIComponent(name)}/restart`, { method: 'POST' }),
  getTransportConfig: (name: string) =>
    apiFetch<Record<string, unknown>>(`/transports/${encodeURIComponent(name)}/config`),
  updateTransportConfig: (name: string, config: Record<string, unknown>) =>
    apiFetch<{ ok: boolean; message: string }>(`/transports/${encodeURIComponent(name)}/config`, {
      method: 'PUT',
      body: JSON.stringify({ config }),
    }),
  transportSchema: (name: string) =>
    apiFetch<TransportSchema>(`/transports/${encodeURIComponent(name)}/schema`),
  logs: async (n = 100, level?: string, source?: string): Promise<LogEntry[]> => {
    const params = new URLSearchParams({ n: String(n) });
    if (level && level !== 'all') params.set('level', level);
    if (source) params.set('source', source);
    const res = await apiFetch<{ logs: LogEntry[]; total: number } | LogEntry[]>(`/logs?${params.toString()}`);
    return Array.isArray(res) ? res : (res.logs ?? []);
  },
  config: () => apiFetch<Config>('/config'),
  updateConfig: (raw: string) =>
    apiFetch<{ ok: boolean; message: string }>('/config', {
      method: 'PUT',
      body: JSON.stringify({ raw }),
    }),
  validateConfig: () =>
    apiFetch<{ valid: boolean; message?: string }>('/config/validate', { method: 'POST' }),
  publicKey: () => apiFetch<PublicKeyInfo>('/keys/public'),
  start: () => apiFetch<{ ok: boolean; message: string }>('/start', { method: 'POST' }),
  stop: () => apiFetch<{ ok: boolean; message: string }>('/stop', { method: 'POST' }),
  restart: () => apiFetch<{ ok: boolean; message: string }>('/restart', { method: 'POST' }),
  reloadConfig: () =>
    apiFetch<{ ok: boolean; message: string }>('/config/reload', { method: 'POST' }),
  configSchema: () => apiFetch<FullConfigSchema>('/config/schema'),
  getConfigSection: (section: string) =>
    apiFetch<ConfigSectionResponse>(`/config/section/${encodeURIComponent(section)}`),
  updateConfigSection: (section: string, data: Record<string, unknown>) =>
    apiFetch<{ ok: boolean; message: string }>(
      `/config/section/${encodeURIComponent(section)}`,
      { method: 'PUT', body: JSON.stringify({ data }) },
    ),
  disconnectSession: (sessionId: string) =>
    apiFetch<{ ok: boolean; message: string }>(
      `/sessions/${encodeURIComponent(sessionId)}/disconnect`,
      { method: 'POST' },
    ),
  health: () =>
    fetch(getApiBase().replace('/api/v1', '') + '/health').then(
      (r) => r.json() as Promise<Record<string, unknown>>,
    ),
};

// ── WebSocket event stream ────────────────────────────────────────────────────

export function connectEventStream(
  onEvent: (event: Record<string, unknown>) => void,
  onClose?: () => void,
): () => void {
  const wsUrl = getWsUrl();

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
