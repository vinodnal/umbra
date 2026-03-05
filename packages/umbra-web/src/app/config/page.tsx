'use client';

import { useEffect, useState } from 'react';
import { CheckCircle, AlertCircle, RefreshCw, Settings2 } from 'lucide-react';
import { api, type Config } from '@/lib/api';

export default function ConfigPage() {
  const [config, setConfig] = useState<Config | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [validating, setValidating] = useState(false);
  const [validResult, setValidResult] = useState<{ valid: boolean; message: string } | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const c = await api.config();
      setConfig(c);
      setError('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load config');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const validate = async () => {
    setValidating(true);
    setValidResult(null);
    try {
      const r = await api.validateConfig();
      setValidResult({ valid: r.valid, message: r.message ?? (r.valid ? 'Config is valid' : 'Validation failed') });
    } catch (e) {
      setValidResult({ valid: false, message: e instanceof Error ? e.message : 'Validation error' });
    } finally {
      setValidating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Configuration</h1>
          <p className="mt-0.5 text-sm text-slate-500">View the active runtime configuration</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={validate}
            disabled={validating || loading}
            className="flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] px-3 py-1.5 text-sm text-slate-400 hover:text-slate-200 disabled:opacity-40"
          >
            <CheckCircle className="h-4 w-4" /> Validate
          </button>
          <button
            onClick={load}
            disabled={loading}
            className="flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] px-3 py-1.5 text-sm text-slate-400 hover:text-slate-200 disabled:opacity-40"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /> Reload
          </button>
        </div>
      </div>

      {validResult && (
        <div
          className={`flex items-center gap-2 rounded-xl border p-3 text-sm ${
            validResult.valid
              ? 'border-emerald-500/20 bg-emerald-500/5 text-emerald-400'
              : 'border-red-500/20 bg-red-500/5 text-red-400'
          }`}
        >
          {validResult.valid ? (
            <CheckCircle className="h-4 w-4 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0" />
          )}
          {validResult.message}
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-500/20 bg-red-500/5 p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-slate-500">
          <Settings2 className="h-4 w-4 animate-spin" /> Loading configuration…
        </div>
      ) : config ? (
        <div className="space-y-4">
          {Object.entries(config).map(([section, value]) => (
            <div key={section} className="card p-5 space-y-3">
              <h2 className="text-sm font-semibold text-umbra-400 font-mono">[{section}]</h2>
              <div className="overflow-x-auto rounded-lg bg-black/40 p-3">
                <pre className="text-xs text-slate-300 whitespace-pre-wrap break-all">
                  {JSON.stringify(value, null, 2)}
                </pre>
              </div>
            </div>
          ))}
        </div>
      ) : null}

      <p className="text-xs text-slate-600">
        Configuration is read-only in the dashboard. Edit <code className="font-mono">umbra.toml</code> and
        restart the daemon to apply changes.
      </p>
    </div>
  );
}
