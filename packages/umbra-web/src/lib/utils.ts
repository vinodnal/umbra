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
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.floor(seconds)}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${Math.floor(seconds % 60)}s`;
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return `${h}h ${m}m`;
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
