/* pm2.config.cjs – Umbra dev stack process definitions.
 * This file is committed as a sensible default (no --reload).
 * It is refreshed each time you run `umbra dev up`.
 * Re-generate:  umbra dev up            (without auto-reload)
 *               umbra dev up --watch    (with --reload for server/client)
 */
'use strict';
const path   = require('path');
const isWin  = process.platform === 'win32';
const root   = __dirname;  // workspace root (same directory as this file)

/**
 * Build a PM2 app entry that spawns *cmd* via the OS shell so that
 * PATH, .cmd wrappers (pnpm.cmd, node.cmd …) and shell shims resolve
 * on every platform.
 */
function shellApp(name, cmd, logName, opts) {
  const logFile = path.join(root, '.umbra-dev-logs', logName + '.log');
  return {
    name,
    // Spawn via OS shell — the only reliable cross-platform approach for
    // executables that may be .cmd wrappers (pnpm, uv) on Windows.
    script     : isWin ? 'cmd' : '/bin/sh',
    interpreter: 'none',
    args       : isWin ? `/c "${cmd}"` : `-c "${cmd}"`,
    cwd        : root,
    // Merge stdout + stderr into one log file so `umbra dev logs` works
    // with a single path per component.
    out_file        : logFile,
    error_file      : logFile,
    merge_logs      : true,
    log_date_format : 'YYYY-MM-DD HH:mm:ss',
    ...opts,
  };
}

module.exports = {
  apps: [
    shellApp(
      'umbra-server',
      'uv run --no-sync umbra start --config config/dev-server.toml',
      'server',
      { autorestart: true,  max_restarts: 10, restart_delay: 2000 }
    ),
    shellApp(
      'umbra-client',
      'uv run --no-sync umbra start --config config/dev-client.toml',
      'client',
      { autorestart: true,  max_restarts: 10, restart_delay: 2000 }
    ),
    shellApp(
      'umbra-web',
      'pnpm --filter umbra-web dev',
      'web',
      { autorestart: false, max_restarts: 3,  restart_delay: 3000 }
    ),
  ],
};
