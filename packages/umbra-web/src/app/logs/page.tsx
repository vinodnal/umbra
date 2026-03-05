'use client';

import { useEffect, useRef, useState } from 'react';
import { Filter, Download, ScrollText } from 'lucide-react';
import { api, type LogEntry } from '@/lib/api';

const LEVEL_COLORS: Record<string, string> = {
  debug: 'text-slate-500',
  info: 'text-slate-300',
  warning: 'text-amber-400',
  error: 'text-red-400',
  critical: 'text-red-500',
};

const LEVELS = ['all', 'debug', 'info', 'warning', 'error', 'critical'];

export default function LogsPage() {
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [level, setLevel] = useState('all');
  const [source, setSource] = useState('');
  const [autoScroll, setAutoScroll] = useState(true);
  const [loading, setLoading] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const load = async () => {
      try {
        const data = await api.logs(200, level === 'all' ? undefined : level, source || undefined);
        setLogs(data);
      } finally {
        setLoading(false);
      }
    };
    void load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [level, source]);

  useEffect(() => {
    if (autoScroll) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [logs, autoScroll]);

  const exportLogs = () => {
    const text = logs
      .map((l) => `[${l.timestamp}] [${l.level.toUpperCase()}] ${l.source ?? ''} ${l.message}`)
      .join('\n');
    const blob = new Blob([text], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `umbra-logs-${Date.now()}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Logs</h1>
          <p className="mt-0.5 text-sm text-slate-500">Real-time log viewer</p>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] px-2 py-1.5">
            <Filter className="h-3.5 w-3.5 text-slate-500" />
            <select
              value={level}
              onChange={(e) => setLevel(e.target.value)}
              className="bg-transparent text-xs text-slate-300 outline-none"
            >
              {LEVELS.map((l) => (
                <option key={l} value={l} className="bg-slate-900">
                  {l}
                </option>
              ))}
            </select>
          </div>

          <input
            type="text"
            placeholder="Filter by source…"
            value={source}
            onChange={(e) => setSource(e.target.value)}
            className="rounded-lg border border-white/[0.08] bg-white/[0.03] px-2.5 py-1.5 text-xs text-slate-300 placeholder-slate-600 outline-none focus:border-umbra-500/50"
          />

          <button
            onClick={() => setAutoScroll((a) => !a)}
            className={`rounded-lg border px-2.5 py-1.5 text-xs ${
              autoScroll
                ? 'border-umbra-500/40 bg-umbra-500/10 text-umbra-400'
                : 'border-white/[0.08] bg-white/[0.03] text-slate-500'
            }`}
          >
            Auto-scroll
          </button>

          <button
            onClick={exportLogs}
            className="flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] px-2.5 py-1.5 text-xs text-slate-400 hover:text-slate-200"
          >
            <Download className="h-3.5 w-3.5" /> Export
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto rounded-xl border border-white/[0.06] bg-black/40 font-mono text-xs">
        {loading ? (
          <div className="flex h-full items-center justify-center text-slate-500">
            <ScrollText className="h-5 w-5 mr-2 animate-pulse" /> Loading…
          </div>
        ) : logs.length === 0 ? (
          <div className="flex h-full items-center justify-center text-slate-600">
            No log entries found
          </div>
        ) : (
          <table className="w-full border-collapse">
            <tbody>
              {logs.map((log, i) => (
                <tr
                  key={i}
                  className="border-b border-white/[0.03] hover:bg-white/[0.02]"
                >
                  <td className="whitespace-nowrap py-1 pl-3 pr-4 text-slate-600">
                    {new Date(log.timestamp).toLocaleTimeString()}
                  </td>
                  <td
                    className={`w-16 whitespace-nowrap py-1 pr-4 text-right font-semibold uppercase ${
                      LEVEL_COLORS[log.level] ?? 'text-slate-400'
                    }`}
                  >
                    {log.level}
                  </td>
                  {log.source && (
                    <td className="whitespace-nowrap py-1 pr-4 text-slate-600">
                      {log.source}
                    </td>
                  )}
                  <td className="py-1 pr-3 text-slate-300">{log.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
