/**
 * Structured client-side logger.
 *
 * Usage:
 *   import { logger } from '@/lib/logger';
 *   logger.info('api:fetch', 'Loaded sessions', { count: 3 });
 *   logger.error('api:fetch', 'Request failed', { error });
 *
 * In production builds (NODE_ENV === 'production'), debug/info messages are
 * suppressed so the browser console stays clean for users.
 */

type LogLevel = 'debug' | 'info' | 'warn' | 'error';

interface LogRecord {
  level: LogLevel;
  scope: string;
  message: string;
  context?: Record<string, unknown>;
  timestamp: string;
}

const LEVEL_ORDER: Record<LogLevel, number> = {
  debug: 0,
  info: 1,
  warn: 2,
  error: 3,
};

const MIN_LEVEL: LogLevel =
  process.env.NODE_ENV === 'production' ? 'warn' : 'debug';

function emit(level: LogLevel, scope: string, message: string, context?: Record<string, unknown>) {
  if (LEVEL_ORDER[level] < LEVEL_ORDER[MIN_LEVEL]) return;

  const record: LogRecord = {
    level,
    scope,
    message,
    context,
    timestamp: new Date().toISOString(),
  };

  const prefix = `[umbra:${scope}]`;
  const args: unknown[] = context ? [prefix, message, context] : [prefix, message];

  switch (level) {
    case 'debug':
      console.debug(...args);
      break;
    case 'info':
      console.info(...args);
      break;
    case 'warn':
      console.warn(...args);
      break;
    case 'error':
      console.error(...args);
      break;
  }

  return record;
}

export const logger = {
  debug: (scope: string, message: string, context?: Record<string, unknown>) =>
    emit('debug', scope, message, context),
  info: (scope: string, message: string, context?: Record<string, unknown>) =>
    emit('info', scope, message, context),
  warn: (scope: string, message: string, context?: Record<string, unknown>) =>
    emit('warn', scope, message, context),
  error: (scope: string, message: string, context?: Record<string, unknown>) =>
    emit('error', scope, message, context),
};
