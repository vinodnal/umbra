// Shared constants — avoids magic numbers/strings scattered across the codebase.

// ── Sizing ────────────────────────────────────────────────────────────────────
export const BYTES_PER_KB = 1024;
export const BYTE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB'] as const;

// ── Poll intervals (ms) ──────────────────────────────────────────────────────
export const POLL_INTERVAL_LOGS_MS = 3_000;
export const POLL_INTERVAL_SESSIONS_MS = 5_000;
export const POLL_INTERVAL_TRANSPORTS_MS = 10_000;

// ── API request timeouts ─────────────────────────────────────────────────────
export const API_REQUEST_TIMEOUT_MS = 15_000;

// ── App metadata ─────────────────────────────────────────────────────────────
/** Must stay in sync with the nearest pyproject.toml version (automated by cz bump). */
export const APP_VERSION = '0.4.0';
export const GITHUB_REPO_URL = 'https://github.com/vinodnal/umbra';
