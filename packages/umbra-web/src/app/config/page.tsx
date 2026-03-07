'use client';

import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { CheckCircle, AlertCircle, RefreshCw, Settings2, FileCode, Edit2, Save, X } from 'lucide-react';
import { toast } from 'sonner';
import { api, type Config } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';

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
