'use client';

import { useEffect, useState } from 'react';
import { motion, type Variants } from 'framer-motion';
import {
  Zap,
  CheckCircle,
  XCircle,
  Activity,
  ArrowUp,
  ArrowDown,
  Wifi,
  WifiOff,
  RotateCcw,
  PowerOff,
  Power,
  Settings,
  Eye,
  EyeOff,
} from 'lucide-react';
import { toast } from 'sonner';
import { api, type Transport, type TunnelStatus, type TransportSchema, type TransportFieldSchema } from '@/lib/api';
import { formatBytes } from '@/lib/utils';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Separator } from '@/components/ui/separator';

const container: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.07 } },
};
const item: Variants = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: 'easeOut' } },
};

// ── Schema-driven config field renderer ────────────────────────────────────────

function FieldInput({
  fieldName,
  schema,
  value,
  onChange,
}: {
  fieldName: string;
  schema: TransportFieldSchema;
  value: unknown;
  onChange: (v: unknown) => void;
}) {
  const [revealed, setRevealed] = useState(false);

  if (schema.enum && schema.enum.length > 0) {
    return (
      <select
        className="w-full rounded-lg border border-border bg-black/40 px-3 py-1.5 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-umbra-500"
        value={String(value ?? '')}
        onChange={(e) => onChange(e.target.value)}
      >
        {schema.enum.map((opt) => (
          <option key={String(opt)} value={String(opt)}>
            {String(opt)}
          </option>
        ))}
      </select>
    );
  }

  if (schema.type === 'boolean') {
    return (
      <button
        type="button"
        onClick={() => onChange(!Boolean(value))}
        className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors focus:outline-none focus:ring-1 focus:ring-umbra-500 ${
          value ? 'bg-umbra-600' : 'bg-muted'
        }`}
        aria-pressed={!!value}
      >
        <span
          className={`inline-block h-3.5 w-3.5 rounded-full bg-white shadow transition-transform ${
            value ? 'translate-x-4' : 'translate-x-0.5'
          }`}
        />
      </button>
    );
  }

  if (schema.type === 'integer' || schema.type === 'number') {
    return (
      <input
        type="number"
        min={schema.minimum != null ? schema.minimum : undefined}
        max={schema.maximum != null ? schema.maximum : undefined}
        step={schema.type === 'integer' ? 1 : undefined}
        className="w-full rounded-lg border border-border bg-black/40 px-3 py-1.5 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-umbra-500"
        value={value === null || value === undefined ? '' : String(value)}
        onChange={(e) => {
          const n = schema.type === 'integer' ? parseInt(e.target.value, 10) : parseFloat(e.target.value);
          onChange(isNaN(n) ? null : n);
        }}
      />
    );
  }

  if (schema.type === 'array') {
    const arrVal = Array.isArray(value) ? (value as unknown[]).join(', ') : String(value ?? '');
    return (
      <input
        type="text"
        placeholder="Comma-separated values"
        className="w-full rounded-lg border border-border bg-black/40 px-3 py-1.5 text-xs font-mono text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-umbra-500"
        value={arrVal}
        onChange={(e) =>
          onChange(
            e.target.value
              .split(',')
              .map((s) => s.trim())
              .filter(Boolean),
          )
        }
      />
    );
  }

  // Default: string (with optional sensitive masking)
  return (
    <div className="relative">
      <input
        type={schema.sensitive && !revealed ? 'password' : 'text'}
        className="w-full rounded-lg border border-border bg-black/40 px-3 py-1.5 pr-8 text-xs font-mono text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-umbra-500"
        value={value === null || value === undefined ? '' : String(value)}
        onChange={(e) => onChange(e.target.value || null)}
        placeholder={fieldName}
      />
      {schema.sensitive && (
        <button
          type="button"
          onClick={() => setRevealed((r) => !r)}
          className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
          tabIndex={-1}
        >
          {revealed ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
        </button>
      )}
    </div>
  );
}

// ── Schema-driven config dialog ────────────────────────────────────────────────

function ConfigDialog({
  name,
  onClose,
}: {
  name: string;
  onClose: () => void;
}) {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [schema, setSchema] = useState<TransportSchema | null>(null);
  const [values, setValues] = useState<Record<string, unknown>>({});

  useEffect(() => {
    void Promise.all([api.transportSchema(name), api.getTransportConfig(name)])
      .then(([s, c]) => {
        setSchema(s);
        setValues(c);
        setLoading(false);
      })
      .catch(() => {
        // Fall back to empty schema so user can still save raw values
        setSchema({ name, fields: {} });
        setLoading(false);
      });
  }, [name]);

  const setField = (key: string, val: unknown) => {
    setValues((prev) => ({ ...prev, [key]: val }));
  };

  const save = async () => {
    setSaving(true);
    try {
      await api.updateTransportConfig(name, values);
      toast.success(`Transport '${name}' config updated. Restart daemon to apply.`);
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Failed to update config');
    } finally {
      setSaving(false);
    }
  };

  // Determine which fields to display: schema fields ∪ current config keys
  const fieldEntries =
    schema && Object.keys(schema.fields).length > 0
      ? Object.entries(schema.fields)
      : Object.keys(values).map((k) => [k, { type: 'string', title: k, description: '', default: null, enum: null, pattern: null, minimum: null, maximum: null, required: false, sensitive: false }] as [string, TransportFieldSchema]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <motion.div
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        className="w-full max-w-lg rounded-xl border border-border bg-card p-6 shadow-xl"
      >
        <h2 className="mb-1 text-lg font-semibold text-foreground">
          Configure: <span className="font-mono text-umbra-400">{name}</span>
        </h2>
        <p className="mb-4 text-xs text-muted-foreground">
          Changes are saved to <code className="font-mono">umbra.toml</code>. Restart the daemon to apply.
        </p>

        {loading ? (
          <div className="flex items-center gap-2 text-muted-foreground text-sm">
            <Activity className="h-4 w-4 animate-spin" /> Loading schema…
          </div>
        ) : (
          <div className="max-h-96 space-y-3 overflow-y-auto pr-1">
            {fieldEntries.map(([fieldName, fieldDef]) => (
              <div key={fieldName}>
                <div className="mb-1 flex items-center justify-between gap-2">
                  <label className="text-xs font-medium text-foreground/80">
                    {fieldDef.title || fieldName}
                    {fieldDef.required && <span className="ml-0.5 text-destructive">*</span>}
                  </label>
                  {fieldDef.description && (
                    <span className="text-right text-[10px] text-muted-foreground">
                      {fieldDef.description}
                    </span>
                  )}
                </div>
                <FieldInput
                  fieldName={fieldName}
                  schema={fieldDef}
                  value={values[fieldName] ?? fieldDef.default ?? ''}
                  onChange={(v) => setField(fieldName, v)}
                />
              </div>
            ))}
          </div>
        )}

        <div className="mt-5 flex justify-end gap-2">
          <Button variant="outline" size="sm" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button size="sm" onClick={save} disabled={saving || loading} className="gap-1.5">
            {saving ? <Activity className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle className="h-3.5 w-3.5" />}
            {saving ? 'Saving…' : 'Save'}
          </Button>
        </div>
      </motion.div>
    </div>
  );
}

export default function TransportsPage() {
  const [transports, setTransports] = useState<Transport[]>([]);
  const [status, setStatus] = useState<TunnelStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actioning, setActioning] = useState<Record<string, string>>({});
  const [configTarget, setConfigTarget] = useState<string | null>(null);
  const [restartingDaemon, setRestartingDaemon] = useState(false);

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

  useEffect(() => {
    void load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, []);

  const doAction = async (
    name: string,
    action: 'enable' | 'disable' | 'restart',
  ) => {
    setActioning((a) => ({ ...a, [name]: action }));
    try {
      let result: { ok: boolean; message: string };
      if (action === 'enable') result = await api.enableTransport(name);
      else if (action === 'disable') result = await api.disableTransport(name);
      else result = await api.restartTransport(name);

      toast.success(result.message);
      await load();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : `Failed to ${action} transport`);
    } finally {
      setActioning((a) => {
        const next = { ...a };
        delete next[name];
        return next;
      });
    }
  };

  const restartDaemon = async () => {
    setRestartingDaemon(true);
    try {
      const r = await api.restart();
      toast.success(r.message ?? 'Restart signal sent');
      setTimeout(() => void load(), 3000);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Failed to restart daemon');
    } finally {
      setRestartingDaemon(false);
    }
  };

  const activeMap = new Map(status?.transports.map((t) => [t.name, t]) ?? []);

  return (
    <>
      {configTarget && (
        <ConfigDialog
          name={configTarget}
          onClose={() => setConfigTarget(null)}
        />
      )}

      <motion.div variants={container} initial="hidden" animate="show" className="space-y-6">
        <motion.div variants={item} className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-foreground">Transports</h1>
            <p className="mt-0.5 text-sm text-muted-foreground">
              Manage installed transport plugins — enable, disable, restart, and configure.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void restartDaemon()}
            disabled={restartingDaemon}
            className="gap-1.5 border-amber-500/30 text-amber-400 hover:bg-amber-500/10"
            title="Restart the daemon to apply transport config changes"
          >
            <RotateCcw className={`h-3.5 w-3.5 ${restartingDaemon ? 'animate-spin' : ''}`} />
            {restartingDaemon ? 'Restarting…' : 'Restart Daemon'}
          </Button>
        </motion.div>

        {error && (
          <motion.div
            variants={item}
            className="rounded-xl border border-destructive/20 bg-destructive/5 p-4 text-sm text-destructive"
          >
            {error}
          </motion.div>
        )}

        {loading ? (
          <div className="flex items-center gap-2 text-muted-foreground">
            <Activity className="h-4 w-4 animate-spin" /> Loading…
          </div>
        ) : (
          <motion.div
            variants={container}
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
          >
            {transports.map((t) => {
              const active = activeMap.get(t.name);
              const busy = actioning[t.name];
              return (
                <motion.div key={t.name} variants={item}>
                  <Card className="group h-full transition-all duration-200 hover:border-umbra-500/30 hover:shadow-[0_0_20px_rgba(77,107,240,0.06)]">
                    <CardHeader className="pb-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="flex h-7 w-7 items-center justify-center rounded-md bg-umbra-600/20">
                            <Zap className="h-3.5 w-3.5 text-umbra-400" />
                          </span>
                          <CardTitle className="font-mono text-sm">{t.name}</CardTitle>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0 flex-wrap justify-end">
                          {t.installed ? (
                            <Badge variant="success" className="gap-1 text-[10px]">
                              <CheckCircle className="h-2.5 w-2.5" /> Installed
                            </Badge>
                          ) : (
                            <Badge variant="secondary" className="gap-1 text-[10px]">
                              <XCircle className="h-2.5 w-2.5" /> Not installed
                            </Badge>
                          )}
                          {t.installed && (
                            <Badge
                              variant={t.enabled ? 'default' : 'secondary'}
                              className="gap-1 text-[10px]"
                            >
                              {t.enabled ? 'Enabled' : 'Disabled'}
                            </Badge>
                          )}
                        </div>
                      </div>
                      {t.description && (
                        <CardDescription className="mt-1.5 text-xs">{t.description}</CardDescription>
                      )}
                    </CardHeader>

                    <CardContent>
                      <Separator className="mb-3" />
                      {active ? (
                        <div className="space-y-2 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="text-muted-foreground">Status</span>
                            <span className="flex items-center gap-1 font-medium text-emerald-400">
                              <Wifi className="h-3 w-3" /> {active.status}
                            </span>
                          </div>
                          <div className="flex items-center justify-between">
                            <span className="flex items-center gap-1 text-muted-foreground">
                              <ArrowUp className="h-3 w-3 text-umbra-400" /> Sent
                            </span>
                            <span className="font-mono text-foreground">
                              {formatBytes(active.bytes_sent)}
                            </span>
                          </div>
                          <div className="flex items-center justify-between">
                            <span className="flex items-center gap-1 text-muted-foreground">
                              <ArrowDown className="h-3 w-3 text-emerald-400" /> Received
                            </span>
                            <span className="font-mono text-foreground">
                              {formatBytes(active.bytes_received)}
                            </span>
                          </div>
                          {active.latency_ms !== null && (
                            <div className="flex items-center justify-between">
                              <span className="text-muted-foreground">Latency</span>
                              <span className="font-mono text-amber-400">
                                {active.latency_ms.toFixed(1)} ms
                              </span>
                            </div>
                          )}
                        </div>
                      ) : (
                        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                          <WifiOff className="h-3.5 w-3.5" /> Not currently active
                        </p>
                      )}

                      {/* Action buttons */}
                      {t.installed && (
                        <div className="mt-3 flex items-center gap-1.5 flex-wrap">
                          {t.enabled ? (
                            <Button
                              variant="outline"
                              size="sm"
                              className="h-7 gap-1 px-2 text-[11px]"
                              disabled={!!busy}
                              onClick={() => void doAction(t.name, 'disable')}
                            >
                              <PowerOff className="h-3 w-3" />
                              {busy === 'disable' ? '…' : 'Disable'}
                            </Button>
                          ) : (
                            <Button
                              variant="outline"
                              size="sm"
                              className="h-7 gap-1 px-2 text-[11px] border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/10"
                              disabled={!!busy}
                              onClick={() => void doAction(t.name, 'enable')}
                            >
                              <Power className="h-3 w-3" />
                              {busy === 'enable' ? '…' : 'Enable'}
                            </Button>
                          )}
                          <Button
                            variant="outline"
                            size="sm"
                            className="h-7 gap-1 px-2 text-[11px]"
                            disabled={!!busy}
                            onClick={() => void doAction(t.name, 'restart')}
                          >
                            <RotateCcw className="h-3 w-3" />
                            {busy === 'restart' ? '…' : 'Restart'}
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="ml-auto h-7 gap-1 px-2 text-[11px]"
                            onClick={() => setConfigTarget(t.name)}
                          >
                            <Settings className="h-3 w-3" />
                            Config
                          </Button>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                </motion.div>
              );
            })}
          </motion.div>
        )}
      </motion.div>
    </>
  );
}
