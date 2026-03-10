'use client';

import { useEffect, useState, useCallback, useMemo } from 'react';
import { motion } from 'framer-motion';
import {
  CheckCircle,
  AlertCircle,
  RefreshCw,
  Settings2,
  FileCode,
  Edit2,
  Save,
  X,
  Zap,
  LayoutList,
  Code2,
  RotateCcw,
} from 'lucide-react';
import { toast } from 'sonner';
import { api, type Config, type FullConfigSchema, type ConfigSectionSchema } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';

// ── Utilities ────────────────────────────────────────────────────────────────

/** Read a possibly-dotted key path from a nested object (e.g. "log.level"). */
function getNestedValue(obj: Record<string, unknown> | undefined, path: string): unknown {
  if (!obj) return undefined;
  const parts = path.split('.');
  let cur: unknown = obj;
  for (const part of parts) {
    if (cur === null || typeof cur !== 'object') return undefined;
    cur = (cur as Record<string, unknown>)[part];
  }
  return cur;
}

/** Convert a flat dotted-key map back to a nested object for API payloads. */
function unflattenDottedKeys(flat: Record<string, unknown>): Record<string, unknown> {
  const result: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(flat)) {
    const parts = key.split('.');
    let cur = result;
    for (let i = 0; i < parts.length - 1; i++) {
      const part = parts[i];
      if (typeof cur[part] !== 'object' || cur[part] === null) cur[part] = {};
      cur = cur[part] as Record<string, unknown>;
    }
    cur[parts[parts.length - 1]] = value;
  }
  return result;
}

// ── Structured section view ──────────────────────────────────────────────────

function FieldValueDisplay({ value, sensitive }: { value: unknown; sensitive: boolean }) {
  const [revealed, setRevealed] = useState(false);

  if (value === null || value === undefined || value === '') {
    return <span className="text-muted-foreground/50 italic">—</span>;
  }

  const displayVal = Array.isArray(value)
    ? value.length === 0
      ? '[]'
      : value.map(String).join(', ')
    : typeof value === 'object'
    ? JSON.stringify(value)
    : String(value);

  if (sensitive && !revealed) {
    return (
      <span className="flex items-center gap-1.5">
        <span className="font-mono text-muted-foreground">••••••••</span>
        <button
          onClick={() => setRevealed(true)}
          className="text-[10px] text-muted-foreground/60 hover:text-muted-foreground underline"
        >
          reveal
        </button>
      </span>
    );
  }

  return (
    <code className="rounded bg-secondary/60 px-1.5 py-0.5 font-mono text-xs text-foreground/90">
      {displayVal}
    </code>
  );
}

/** Coerce a string form value to the appropriate type based on the JSON schema type. */
function coerceFieldValue(raw: string, schemaType: string | undefined): unknown {
  if (schemaType === 'boolean') return raw === 'true';
  if (schemaType === 'integer') { const n = parseInt(raw, 10); return isNaN(n) ? null : n; }
  if (schemaType === 'number') { const n = parseFloat(raw); return isNaN(n) ? null : n; }
  if (schemaType === 'array') {
    if (!raw.trim()) return [];
    try { return JSON.parse(raw); } catch { return raw.split(',').map((s) => s.trim()).filter(Boolean); }
  }
  if (schemaType === 'object') {
    if (!raw.trim()) return {};
    try { return JSON.parse(raw); } catch { return raw; }
  }
  return raw;
}

function FieldInput({
  fieldKey,
  value,
  schemaType,
  schemaEnum,
  placeholder,
  sensitive,
  onChange,
}: {
  fieldKey: string;
  value: string;
  schemaType: string | undefined;
  schemaEnum?: unknown[] | null;
  placeholder?: string;
  sensitive: boolean;
  onChange: (v: string) => void;
}) {
  if (schemaEnum && schemaEnum.length > 0) {
    return (
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-md border border-border bg-black/40 px-2 py-1.5 text-xs text-foreground/90 focus:outline-none focus:ring-1 focus:ring-umbra-500"
      >
        {(value === '' || !schemaEnum.map(String).includes(value)) && (
          <option value="" disabled>— select —</option>
        )}
        {schemaEnum.map((opt) => (
          <option key={String(opt)} value={String(opt)}>{String(opt)}</option>
        ))}
      </select>
    );
  }
  if (schemaType === 'boolean') {
    return (
      <input
        type="checkbox"
        checked={value === 'true'}
        onChange={(e) => onChange(e.target.checked ? 'true' : 'false')}
        className="h-4 w-4 rounded border-border"
      />
    );
  }
  if (schemaType === 'object' || schemaType === 'array') {
    return (
      <textarea
        rows={2}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full resize-none rounded-md border border-border bg-black/40 px-2 py-1.5 font-mono text-xs text-foreground/90 focus:outline-none focus:ring-1 focus:ring-umbra-500"
        spellCheck={false}
      />
    );
  }
  return (
    <input
      type={sensitive ? 'password' : schemaType === 'integer' || schemaType === 'number' ? 'number' : 'text'}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      autoComplete={sensitive ? 'new-password' : 'off'}
      placeholder={placeholder}
      className="w-full rounded-md border border-border bg-black/40 px-2 py-1.5 font-mono text-xs text-foreground/90 focus:outline-none focus:ring-1 focus:ring-umbra-500"
    />
  );
}

function ConfigSectionCard({
  sectionName,
  sectionData,
  schema,
  onSaved,
}: {
  sectionName: string;
  sectionData: Record<string, unknown> | undefined;
  schema: ConfigSectionSchema | undefined;
  onSaved: () => void;
}) {
  const fields = schema?.fields ?? {};
  const allKeys = useMemo(
    () => Object.keys(fields).length > 0 ? Object.keys(fields) : Object.keys(sectionData ?? {}),
    [fields, sectionData],
  );

  const [isEditing, setIsEditing] = useState(false);
  const [editValues, setEditValues] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  const startEdit = useCallback(() => {
    const initial: Record<string, string> = {};
    for (const key of allKeys) {
      const val = getNestedValue(sectionData, key);
      let strVal: string;
      if (val === null || val === undefined) {
        strVal = '';
      } else if (typeof val === 'object') {
        try { strVal = JSON.stringify(val); } catch { strVal = '[object]'; }
      } else {
        strVal = String(val);
      }
      initial[key] = strVal;
    }
    setEditValues(initial);
    setIsEditing(true);
  }, [allKeys, sectionData]);

  const cancelEdit = () => {
    setIsEditing(false);
    setEditValues({});
  };

  const saveSection = async () => {
    setSaving(true);
    try {
      const flat: Record<string, unknown> = {};
      for (const key of allKeys) {
        const raw = editValues[key] ?? '';
        const schemaType = fields[key]?.type;
        flat[key] = coerceFieldValue(raw, schemaType);
      }
      const payload = unflattenDottedKeys(flat);
      const result = await api.updateConfigSection(sectionName, payload);
      toast.success(result.message);
      setIsEditing(false);
      onSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Failed to save section');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="font-mono text-sm text-umbra-400">
              [{sectionName}]
            </CardTitle>
            {schema?.description && (
              <CardDescription className="mt-0.5 text-xs">{schema.description}</CardDescription>
            )}
          </div>
          <div className="flex items-center gap-2">
            {schema?.requires_restart === false && (
              <Badge variant="secondary" className="gap-1 text-[10px] text-amber-400 border-amber-500/20">
                <Zap className="h-2.5 w-2.5" />
                Hot Reload
              </Badge>
            )}
            {isEditing ? (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={cancelEdit}
                  disabled={saving}
                  className="h-7 gap-1 px-2 text-[11px]"
                >
                  <X className="h-3 w-3" />
                  Cancel
                </Button>
                <Button
                  size="sm"
                  onClick={() => void saveSection()}
                  disabled={saving}
                  className="h-7 gap-1 px-2 text-[11px]"
                >
                  {saving ? (
                    <RefreshCw className="h-3 w-3 animate-spin" />
                  ) : (
                    <Save className="h-3 w-3" />
                  )}
                  {saving ? 'Saving…' : 'Save'}
                </Button>
              </>
            ) : (
              <Button
                variant="outline"
                size="sm"
                onClick={startEdit}
                className="h-7 gap-1 px-2 text-[11px]"
              >
                <Edit2 className="h-3 w-3" />
                Edit
              </Button>
            )}
          </div>
        </div>
      </CardHeader>
      <CardContent>
        <div className="divide-y divide-border/30">
          {allKeys.map((key) => {
            const fieldDef = fields[key];
            const value = getNestedValue(sectionData, key);
            const isHotReload = fieldDef?.hot_reload ?? false;
            const isSensitive = fieldDef?.sensitive ?? false;

            return (
              <div key={key} className="flex items-start gap-4 py-2.5">
                <div className="w-48 shrink-0">
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono text-xs font-medium text-foreground/80">{key}</span>
                    {isHotReload && (
                      <span title="Hot-reloadable">
                        <Zap className="h-2.5 w-2.5 shrink-0 text-amber-400/70" />
                      </span>
                    )}
                  </div>
                  {fieldDef?.title && fieldDef.title !== key && (
                    <p className="mt-px text-[10px] text-muted-foreground/60">{fieldDef.title}</p>
                  )}
                  <p
                    className="mt-0.5 select-all text-[9px] font-mono text-muted-foreground/30"
                    title="Set this field via environment variable"
                  >
                    UMBRA_{sectionName.toUpperCase()}__{key.toUpperCase().replace(/\./g, '__')}
                  </p>
                </div>
                <div className="flex-1 min-w-0">
                  {isEditing ? (
                    <FieldInput
                      fieldKey={key}
                      value={editValues[key] ?? ''}
                      schemaType={fieldDef?.type}
                      schemaEnum={fieldDef?.enum}
                      placeholder={fieldDef?.pattern ? `Pattern: ${fieldDef.pattern}` : undefined}
                      sensitive={isSensitive}
                      onChange={(v) => setEditValues((prev) => ({ ...prev, [key]: v }))}
                    />
                  ) : (
                    <FieldValueDisplay value={value} sensitive={isSensitive} />
                  )}
                  {fieldDef?.description && !isEditing && (
                    <p className="mt-1 text-[11px] text-muted-foreground/50 leading-tight">
                      {fieldDef.description}
                    </p>
                  )}
                </div>
                <div className="shrink-0 text-right">
                  <span className="text-[10px] text-muted-foreground/40 font-mono">
                    {fieldDef?.type ?? typeof value}
                    {fieldDef?.minimum != null && fieldDef?.maximum != null
                      ? ` [${fieldDef.minimum}–${fieldDef.maximum}]`
                      : fieldDef?.minimum != null
                      ? ` [≥${fieldDef.minimum}]`
                      : fieldDef?.maximum != null
                      ? ` [≤${fieldDef.maximum}]`
                      : ''}
                  </span>
                  {fieldDef?.enum && (fieldDef.enum as unknown[]).length > 0 && (
                    <p className="mt-0.5 text-[9px] text-muted-foreground/30 font-mono">
                      {(fieldDef.enum as unknown[]).join(' | ')}
                    </p>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

// ── Main config page ──────────────────────────────────────────────────────────

export default function ConfigPage() {
  const [config, setConfig] = useState<Config | null>(null);
  const [schema, setSchema] = useState<FullConfigSchema | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [validating, setValidating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [hotReloading, setHotReloading] = useState(false);
  const [restartingDaemon, setRestartingDaemon] = useState(false);
  const [validResult, setValidResult] = useState<{ valid: boolean; message: string } | null>(null);
  const [editMode, setEditMode] = useState(false);
  const [viewMode, setViewMode] = useState<'structured' | 'raw'>('structured');
  const [editedRaw, setEditedRaw] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [c, s] = await Promise.all([
        api.config(),
        api.configSchema().catch(() => null),
      ]);
      setConfig(c);
      setEditedRaw(c.raw);
      setSchema(s);
      setError('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load config');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const validate = async () => {
    setValidating(true);
    setValidResult(null);
    try {
      const r = await api.validateConfig();
      const msg = r.message ?? (r.valid ? 'Configuration is valid ✓' : 'Validation failed');
      setValidResult({ valid: r.valid, message: msg });
      if (r.valid) toast.success(msg);
      else toast.error(msg);
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'Validation error';
      setValidResult({ valid: false, message: msg });
      toast.error(msg);
    } finally {
      setValidating(false);
    }
  };

  const saveConfig = async () => {
    setSaving(true);
    setValidResult(null);
    try {
      const result = await api.updateConfig(editedRaw);
      toast.success(result.message);
      setEditMode(false);
      await load();
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'Failed to save config';
      setValidResult({ valid: false, message: msg });
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  };

  const hotReload = async () => {
    setHotReloading(true);
    setValidResult(null);
    try {
      const r = await api.reloadConfig();
      toast.success(r.message);
      await load();
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'Hot reload failed';
      setValidResult({ valid: false, message: msg });
      toast.error(msg);
    } finally {
      setHotReloading(false);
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

  const cancelEdit = () => {
    setEditedRaw(config?.raw ?? '');
    setEditMode(false);
    setValidResult(null);
  };

  // Sections shown in structured view (core sections only; transport.* via transports page)
  const CORE_SECTIONS = ['general', 'client', 'server', 'api', 'metrics'];

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Configuration</h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {editMode
              ? 'Editing umbra.toml — changes are saved to disk.'
              : 'View and edit the active runtime configuration.'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {editMode ? (
            <>
              <Button variant="outline" size="sm" onClick={cancelEdit} disabled={saving} className="gap-1.5">
                <X className="h-3.5 w-3.5" />
                Cancel
              </Button>
              <Button size="sm" onClick={saveConfig} disabled={saving || loading} className="gap-1.5">
                {saving ? (
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Save className="h-3.5 w-3.5" />
                )}
                {saving ? 'Saving…' : 'Save'}
              </Button>
            </>
          ) : (
            <>
              {/* View mode toggle */}
              <div className="flex gap-0.5 rounded-lg border border-border bg-card p-0.5">
                <button
                  onClick={() => setViewMode('structured')}
                  className={`flex items-center gap-1 rounded-md px-2.5 py-1 text-xs transition-colors ${
                    viewMode === 'structured'
                      ? 'bg-secondary text-foreground'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <LayoutList className="h-3 w-3" />
                  Structured
                </button>
                <button
                  onClick={() => setViewMode('raw')}
                  className={`flex items-center gap-1 rounded-md px-2.5 py-1 text-xs transition-colors ${
                    viewMode === 'raw'
                      ? 'bg-secondary text-foreground'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <Code2 className="h-3 w-3" />
                  Raw
                </button>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={validate}
                disabled={validating || loading}
                className="gap-1.5"
              >
                <CheckCircle className="h-3.5 w-3.5" />
                {validating ? 'Validating…' : 'Validate'}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={hotReload}
                disabled={hotReloading || loading}
                className="gap-1.5 border-amber-500/30 text-amber-400 hover:bg-amber-500/10"
                title="Apply hot-reloadable fields (log level, API key, CORS) to the running daemon without restart"
              >
                <Zap className={`h-3.5 w-3.5 ${hotReloading ? 'animate-pulse' : ''}`} />
                {hotReloading ? 'Reloading…' : 'Hot Reload'}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void restartDaemon()}
                disabled={restartingDaemon || loading}
                className="gap-1.5 border-amber-500/30 text-amber-400 hover:bg-amber-500/10"
                title="Restart the daemon to apply all config changes"
              >
                <RotateCcw className={`h-3.5 w-3.5 ${restartingDaemon ? 'animate-spin' : ''}`} />
                {restartingDaemon ? 'Restarting…' : 'Restart Daemon'}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={load}
                disabled={loading}
                className="gap-1.5"
              >
                <RotateCcw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
                Reload
              </Button>
              <Button
                size="sm"
                onClick={() => setEditMode(true)}
                disabled={loading || !config?.raw}
                className="gap-1.5"
              >
                <Edit2 className="h-3.5 w-3.5" />
                Edit
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Validation result */}
      {validResult && (
        <motion.div
          initial={{ opacity: 0, y: -4 }}
          animate={{ opacity: 1, y: 0 }}
          className={`flex items-center gap-2 rounded-xl border p-3 text-sm ${
            validResult.valid
              ? 'border-emerald-500/20 bg-emerald-500/5 text-emerald-400'
              : 'border-destructive/20 bg-destructive/5 text-destructive'
          }`}
        >
          {validResult.valid ? (
            <CheckCircle className="h-4 w-4 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0" />
          )}
          {validResult.message}
        </motion.div>
      )}

      {error && (
        <div className="rounded-xl border border-destructive/20 bg-destructive/5 p-4 text-sm text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-muted-foreground">
          <Settings2 className="h-4 w-4 animate-spin" /> Loading configuration…
        </div>
      ) : config ? (
        <div className="space-y-4">
          {editMode ? (
            /* ── Raw TOML editor ── */
            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center gap-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <FileCode className="h-4 w-4 text-umbra-400" />
                    umbra.toml
                  </CardTitle>
                  <Badge variant="default" className="text-[10px]">editing</Badge>
                </div>
                <CardDescription className="text-xs text-amber-400/80">
                  Edit the TOML below and click Save. Changes will be written to disk immediately.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <textarea
                  className="scrollbar-thin h-96 w-full resize-none rounded-lg border border-border bg-black/50 p-4 font-mono text-xs text-foreground/90 focus:outline-none focus:ring-1 focus:ring-umbra-500"
                  value={editedRaw}
                  onChange={(e) => setEditedRaw(e.target.value)}
                  spellCheck={false}
                />
              </CardContent>
            </Card>
          ) : viewMode === 'structured' ? (
            /* ── Structured section view ── */
            <>
              {CORE_SECTIONS.map((sectionName) => {
                const sectionData = config.sections?.[sectionName] as
                  | Record<string, unknown>
                  | undefined;
                const sectionSchema = schema?.sections?.[sectionName];
                if (!sectionData && !sectionSchema) return null;
                return (
                  <ConfigSectionCard
                    key={sectionName}
                    sectionName={sectionName}
                    sectionData={sectionData}
                    schema={sectionSchema}
                    onSaved={() => void load()}
                  />
                );
              })}
              {/* Transport section summary (details managed on Transports page) */}
              {config.transports.length > 0 && (
                <Card>
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between">
                      <CardTitle className="font-mono text-sm text-umbra-400">
                        [transport.*]
                      </CardTitle>
                      <Badge variant="secondary" className="text-[10px]">
                        {config.transports.length} configured
                      </Badge>
                    </div>
                    <CardDescription className="text-xs">
                      Transport-specific config is managed on the{' '}
                      <a href="/transports" className="text-umbra-400 underline underline-offset-2">
                        Transports
                      </a>{' '}
                      page.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="flex flex-wrap gap-2">
                      {config.transports.map((t) => (
                        <code
                          key={t}
                          className="rounded bg-secondary/60 px-2 py-0.5 font-mono text-xs text-umbra-400"
                        >
                          {t}
                        </code>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              )}
            </>
          ) : (
            /* ── Raw TOML view ── */
            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center gap-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <FileCode className="h-4 w-4 text-umbra-400" />
                    umbra.toml
                  </CardTitle>
                  <Badge variant="secondary" className="text-[10px]">raw</Badge>
                </div>
              </CardHeader>
              <CardContent>
                <div className="scrollbar-thin max-h-[32rem] overflow-y-auto rounded-lg bg-black/50 p-4">
                  <pre className="whitespace-pre-wrap break-all font-mono text-xs text-foreground/80">
                    {config.raw || '# No umbra.toml found on the server.'}
                  </pre>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      ) : null}

      {!editMode && (
        <>
          <Separator />
          <div className="space-y-1 text-xs text-muted-foreground">
            <p>
              Click <strong>Edit</strong> to modify{' '}
              <code className="rounded bg-secondary px-1 py-0.5 font-mono">umbra.toml</code>{' '}
              directly from the dashboard. Most changes require a daemon restart.
            </p>
            <p>
              <Zap className="inline h-3 w-3 text-amber-400" />{' '}
              <strong className="text-amber-400/80">Hot Reload</strong> applies{' '}
              <code className="rounded bg-secondary px-1 py-0.5 font-mono">log.level</code>,{' '}
              <code className="rounded bg-secondary px-1 py-0.5 font-mono">api.api_key</code>,{' '}
              <code className="rounded bg-secondary px-1 py-0.5 font-mono">cors_origins</code>, and{' '}
              <code className="rounded bg-secondary px-1 py-0.5 font-mono">allowed_keys_dir</code>{' '}
              to the running daemon without a restart.
            </p>
            <p>
              <strong className="text-foreground/70">Env overrides:</strong> Set any field with{' '}
              <code className="rounded bg-secondary px-1 py-0.5 font-mono">UMBRA_SECTION__KEY=value</code>{' '}
              (double underscore). Nested keys also work:{' '}
              <code className="rounded bg-secondary px-1 py-0.5 font-mono">UMBRA_GENERAL__LOG__LEVEL=debug</code>.{' '}
              Env vars take precedence over{' '}
              <code className="rounded bg-secondary px-1 py-0.5 font-mono">umbra.toml</code>.
              Each field&apos;s env var name is shown below the field key.
            </p>
          </div>
        </>
      )}
    </motion.div>
  );
}
