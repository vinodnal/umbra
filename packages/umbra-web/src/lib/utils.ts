import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  const value = bytes / Math.pow(k, i);
  // Keep one decimal place only if it's not a whole number
  return `${i === 0 ? Math.floor(value) : value.toFixed(1)} ${sizes[i]}`;
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null || isNaN(seconds)) return '—';
  const s = Math.floor(seconds);
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const rem = s % 60;
  return `${h}h ${m}m ${rem}s`;
}

export function statusColor(state: string): string {
  switch (state.toLowerCase()) {
    case 'running':    return 'text-emerald-400';
    case 'starting':   return 'text-amber-400';
    case 'stopped':    return 'text-slate-500';
    case 'failed':     return 'text-red-400';
    case 'reconnecting': return 'text-orange-400';
    default:           return 'text-slate-400';
  }
}

export function statusDotClass(state: string): string {
  switch (state.toLowerCase()) {
    case 'running':    return 'status-dot running';
    case 'starting':   return 'status-dot starting';
    case 'stopped':    return 'status-dot stopped';
    case 'failed':     return 'status-dot error';
    default:           return 'status-dot stopped';
  }
}
