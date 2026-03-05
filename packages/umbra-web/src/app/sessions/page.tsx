'use client';

import { useEffect, useState } from 'react';
import { Users, Clock, ArrowDown, ArrowUp, Activity } from 'lucide-react';
import { api, type Session } from '@/lib/api';
import { formatBytes, formatDuration } from '@/lib/utils';

export default function SessionsPage() {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const load = async () => {
      try {
        setSessions(await api.sessions());
        setError('');
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to load sessions');
      } finally {
        setLoading(false);
      }
    };
    void load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">Sessions</h1>
        <p className="mt-0.5 text-sm text-slate-500">Active authenticated tunnel sessions</p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/20 bg-red-500/5 p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-slate-500">
          <Activity className="h-4 w-4 animate-spin" /> Loading…
        </div>
      ) : sessions.length === 0 ? (
        <div className="card p-12 text-center text-slate-500">
          <Users className="h-10 w-10 mx-auto mb-3 opacity-30" />
          <p>No active sessions</p>
        </div>
      ) : (
        <div className="space-y-3">
          {sessions.map((s) => (
            <div key={s.session_id} className="card card-hover p-4 flex flex-col sm:flex-row sm:items-center gap-4">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="status-dot running" />
                  <span className="font-mono text-sm text-slate-200">{s.session_id}</span>
                </div>
                <div className="mt-1 text-xs text-slate-500 space-x-3">
                  <span>Fingerprint: <span className="font-mono text-slate-400">{s.client_fingerprint.slice(0, 16)}…</span></span>
                  <span>Transport: <span className="text-umbra-400">{s.transport}</span></span>
                  <span>From: {s.remote_addr}</span>
                </div>
              </div>
              <div className="flex items-center gap-6 text-xs text-slate-500 shrink-0">
                <span className="flex items-center gap-1">
                  <Activity className="h-3 w-3" /> {s.active_streams} streams
                </span>
                <span className="flex items-center gap-1">
                  <ArrowUp className="h-3 w-3 text-umbra-400" /> {formatBytes(s.bytes_sent)}
                </span>
                <span className="flex items-center gap-1">
                  <ArrowDown className="h-3 w-3 text-emerald-400" /> {formatBytes(s.bytes_received)}
                </span>
                <span className="flex items-center gap-1">
                  <Clock className="h-3 w-3" /> {formatDuration(s.uptime)}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
