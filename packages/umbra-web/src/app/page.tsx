'use client';

import { useEffect, useState, useCallback } from 'react';
import { Activity, ArrowDown, ArrowUp, Cpu, Users, Zap } from 'lucide-react';
import { api, type TunnelStatus, type Stats } from '@/lib/api';
import { formatBytes, formatDuration, statusDotClass, statusColor } from '@/lib/utils';
import { StatCard } from '@/components/stat-card';
import { BandwidthChart } from '@/components/bandwidth-chart';

export default function DashboardPage() {
  const [status, setStatus] = useState<TunnelStatus | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string>('');
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const [s, st] = await Promise.all([api.status(), api.stats()]);
      setStatus(s);
      setStats(st);
      setError('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Cannot reach Umbra API');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(refresh, 5000);
    return () => clearInterval(timer);
  }, [refresh]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64 text-slate-500">
        <Activity className="h-5 w-5 animate-spin mr-2" />
        Connecting to Umbra API…
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-red-500/20 bg-red-500/5 p-6 text-center">
        <p className="text-red-400 font-medium">Connection Error</p>
        <p className="mt-1 text-sm text-slate-500">{error}</p>
        <button
          onClick={() => void refresh()}
          className="mt-4 rounded-lg bg-red-500/20 hover:bg-red-500/30 px-4 py-2 text-sm text-red-300 transition-colors"
        >
          Retry
        </button>
      </div>
    );
  }

  const state = status?.state ?? 'stopped';

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Dashboard</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Real-time Umbra tunnel overview
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-full border border-white/5 bg-white/[0.02] px-4 py-2">
          <span className={statusDotClass(state)} />
          <span className={`text-sm font-medium capitalize ${statusColor(state)}`}>
            {state}
          </span>
          {stats?.uptime_seconds ? (
            <span className="ml-1 text-xs text-slate-500">
              · {formatDuration(stats.uptime_seconds)}
            </span>
          ) : null}
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <StatCard
          title="Active Sessions"
          value={status?.active_sessions ?? 0}
          sub="authenticated clients"
          icon={Users}
        />
        <StatCard
          title="Active Streams"
          value={status?.active_streams ?? 0}
          sub="multiplexed flows"
          icon={Activity}
        />
        <StatCard
          title="Data Sent"
          value={stats ? formatBytes(stats.bytes_sent) : '—'}
          sub={`total outbound`}
          icon={ArrowUp}
          iconColor="bg-emerald-500/10 text-emerald-400"
        />
        <StatCard
          title="Data Received"
          value={stats ? formatBytes(stats.bytes_received) : '—'}
          sub={`total inbound`}
          icon={ArrowDown}
          iconColor="bg-blue-500/10 text-blue-400"
        />
      </div>

      {/* Bandwidth chart */}
      <div className="card p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-slate-300">Bandwidth Over Time</h2>
          <span className="text-xs text-slate-500">Updates every 5 s</span>
        </div>
        <BandwidthChart stats={stats} />
      </div>

      {/* Transport status */}
      {(status?.transports?.length ?? 0) > 0 && (
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-300 mb-4">Active Transports</h2>
          <div className="space-y-3">
            {status!.transports.map((t) => (
              <div key={t.name} className="flex items-center gap-4 rounded-lg bg-white/[0.02] px-4 py-3">
                <Zap className="h-4 w-4 text-umbra-400 shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-slate-200 font-mono">{t.name}</p>
                  <p className="text-xs text-slate-500">{t.status}</p>
                </div>
                <div className="text-right text-xs text-slate-500">
                  <div>↑ {formatBytes(t.bytes_sent)}</div>
                  <div>↓ {formatBytes(t.bytes_received)}</div>
                </div>
                {t.latency_ms !== null && (
                  <Cpu className="h-4 w-4 text-slate-600 ml-2" />
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
