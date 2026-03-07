'use client';

import { useEffect, useState } from 'react';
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

// ── Structured section view ──────────────────────────────────────────────────

function FieldValueDisplay({ value, sensitive }: { value: unknown; sensitive: boolean }) {
  const [revealed, setRevealed] = useState(false);

  if (value === null || value === undefined || value === '') {
    return <span className="text-muted-foreground/50 italic">—</span>;
  }

  const displayVal = typeof value === 'object' ? JSON.stringify(value) : String(value);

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

function ConfigSectionCard({
  sectionName,
  sectionData,
  schema,
}: {
  sectionName: string;
  sectionData: Record<string, unknown> | undefined;
  schema: ConfigSectionSchema | undefined;
}) {
  const fields = schema?.fields ?? {};
  const allKeys = Object.keys(fields).length > 0 ? Object.keys(fields) : Object.keys(sectionData ?? {});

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
          {schema?.requires_restart === false && (
            <Badge variant="secondary" className="gap-1 text-[10px] text-amber-400 border-amber-500/20">
              <Zap className="h-2.5 w-2.5" />
              Hot Reload
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent>
        <div className="divide-y divide-border/30">
          {allKeys.map((key) => {
            const fieldDef = fields[key];
            const value = sectionData?.[key];
            const isHotReload = fieldDef?.hot_reload ?? false;
            const isSensitive = fieldDef?.sensitive ?? false;

            return (
              <div key={key} className="flex items-start gap-4 py-2.5">
                <div className="w-48 shrink-0">
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono text-xs font-medium text-foreground/80">{key}</span>
                    {isHotReload && (
                      <Zap className="h-2.5 w-2.5 shrink-0 text-amber-400/70" title="Hot-reloadable" />
                    )}
                  </div>
                  {fieldDef?.title && fieldDef.title !== key && (
                    <p className="mt-px text-[10px] text-muted-foreground/60">{fieldDef.title}</p>
                  )}
                </div>
                <div className="flex-1 min-w-0">
                  <FieldValueDisplay value={value} sensitive={isSensitive} />
                  {fieldDef?.description && (
                    <p className="mt-1 text-[11px] text-muted-foreground/50 leading-tight">
                      {fieldDef.description}
                    </p>
                  )}
                </div>
                <div className="shrink-0 text-[10px] text-muted-foreground/40 font-mono">
                  {fieldDef?.type ?? typeof value}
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
  const [validResult, setValidResult] = useState<{ valid: boolean; message: string } | null>(null);
  const [editMode, setEditMode] = useState(false);
  const [viewMode, setViewMode] = useState<'structured' | 'raw'>('structured');
  const [editedRaw, setEditedRaw] = useState('');

  const load = async () => {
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
  };

  useEffect(() => {
    void load();
  }, []);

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
          </div>
        </>
      )}
    </motion.div>
  );
}


export default function ConfigPage() {
  const [config, setConfig] = useState<Config | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [validating, setValidating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [validResult, setValidResult] = useState<{ valid: boolean; message: string } | null>(null);
  const [editMode, setEditMode] = useState(false);
  const [editedRaw, setEditedRaw] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const c = await api.config();
      setConfig(c);
      setEditedRaw(c.raw);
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

  const cancelEdit = () => {
    setEditedRaw(config?.raw ?? '');
    setEditMode(false);
    setValidResult(null);
  };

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
            {editMode ? 'Editing umbra.toml — changes are saved to disk.' : 'View and edit the active runtime configuration.'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {editMode ? (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={cancelEdit}
                disabled={saving}
                className="gap-1.5"
              >
                <X className="h-3.5 w-3.5" />
                Cancel
              </Button>
              <Button
                size="sm"
                onClick={saveConfig}
                disabled={saving || loading}
                className="gap-1.5"
              >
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
                onClick={load}
                disabled={loading}
                className="gap-1.5"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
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
          {/* Raw TOML — editable in edit mode */}
          <Card>
            <CardHeader className="pb-3">
              <div className="flex items-center gap-2">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <FileCode className="h-4 w-4 text-umbra-400" />
                  umbra.toml
                </CardTitle>
                <Badge variant={editMode ? 'default' : 'secondary'} className="text-[10px]">
                  {editMode ? 'editing' : 'raw'}
                </Badge>
              </div>
              {editMode && (
                <CardDescription className="text-xs text-amber-400/80">
                  Edit the TOML below and click Save. Changes will be written to disk immediately.
                </CardDescription>
              )}
            </CardHeader>
            <CardContent>
              {editMode ? (
                <textarea
                  className="scrollbar-thin h-96 w-full resize-none rounded-lg border border-border bg-black/50 p-4 font-mono text-xs text-foreground/90 focus:outline-none focus:ring-1 focus:ring-umbra-500"
                  value={editedRaw}
                  onChange={(e) => setEditedRaw(e.target.value)}
                  spellCheck={false}
                />
              ) : (
                <div className="scrollbar-thin max-h-96 overflow-y-auto rounded-lg bg-black/50 p-4">
                  <pre className="whitespace-pre-wrap break-all font-mono text-xs text-foreground/80">
                    {config.raw || '# No umbra.toml found on the server.'}
                  </pre>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Parsed sections (read-only, hidden in edit mode) */}
          {!editMode &&
            config.sections &&
            Object.entries(config.sections).map(([section, value]) => (
              <Card key={section}>
                <CardHeader className="pb-2">
                  <CardTitle className="font-mono text-sm text-umbra-400">[{section}]</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="scrollbar-thin overflow-x-auto rounded-lg bg-black/40 p-3">
                    <pre className="whitespace-pre-wrap break-all font-mono text-xs text-foreground/80">
                      {JSON.stringify(value, null, 2)}
                    </pre>
                  </div>
                </CardContent>
              </Card>
            ))}
        </div>
      ) : null}

      {!editMode && (
        <>
          <Separator />
          <p className="text-xs text-muted-foreground">
            Click <strong>Edit</strong> to modify{' '}
            <code className="rounded bg-secondary px-1 py-0.5 font-mono">umbra.toml</code> directly
            from the dashboard. Restart the daemon to apply changes.
          </p>
        </>
      )}
    </motion.div>
  );
}
