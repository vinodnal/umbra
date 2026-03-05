'use client';

import { useEffect, useState } from 'react';
import { Zap, CheckCircle, XCircle, Activity } from 'lucide-react';
import { api, type Transport, type TunnelStatus } from '@/lib/api';
import { formatBytes } from '@/lib/utils';

export default function TransportsPage() {
  const [transports, setTransports] = useState<Transport[]>([]);
  const [status, setStatus] = useState<TunnelStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const load = async () => {
      try {
        const [t, s] = await Promise.all([api.transports(), api.status()]);
        setTransports(t);
        setStatus(s);
        setError('');
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to load transports');
      } finally {
        setLoading(false);
      }
    };
    void load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, []);

  const activeMap = new Map(status?.transports.map((t) => [t.name, t]) ?? []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">Transports</h1>
        <p className="mt-0.5 text-sm text-slate-500">Installed transport plugins</p>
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
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {transports.map((t) => {
            const active = activeMap.get(t.name);
            return (
              <div key={t.name} className="card card-hover p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Zap className="h-4 w-4 text-umbra-400" />
                    <span className="font-mono text-sm font-semibold text-slate-200">{t.name}</span>
                  </div>
                  {t.installed ? (
                    <CheckCircle className="h-4 w-4 text-emerald-400" />
                  ) : (
                    <XCircle className="h-4 w-4 text-slate-600" />
                  )}
                </div>

                {t.description && (
                  <p className="text-xs text-slate-500">{t.description}</p>
                )}

                {active ? (
                  <div className="rounded-lg bg-white/[0.02] px-3 py-2 text-xs space-y-1">
                    <div className="flex justify-between">
                      <span className="text-slate-500">Status</span>
                      <span className="text-emerald-400 font-medium">{active.status}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Sent</span>
                      <span className="text-slate-300">{formatBytes(active.bytes_sent)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Received</span>
                      <span className="text-slate-300">{formatBytes(active.bytes_received)}</span>
                    </div>
                    {active.latency_ms !== null && (
                      <div className="flex justify-between">
                        <span className="text-slate-500">Latency</span>
                        <span className="text-slate-300">{active.latency_ms.toFixed(1)} ms</span>
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-slate-600">Not currently active</p>
                )}
              </div>
            );
          })}

          {transports.length === 0 && (
            <div className="col-span-full card p-12 text-center text-slate-500">
              <Zap className="h-10 w-10 mx-auto mb-3 opacity-30" />
              <p>No transports installed</p>
              <p className="mt-1 text-xs">Install <code className="font-mono">umbra-transport-raw</code> to get started</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
