'use client';

import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { CheckCircle, AlertCircle, RefreshCw, Settings2, FileCode } from 'lucide-react';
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
            View the active runtime configuration
          </p>
        </div>
        <div className="flex items-center gap-2">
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
          {/* Raw TOML */}
          {config.raw && (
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
                <div className="scrollbar-thin max-h-64 overflow-y-auto rounded-lg bg-black/50 p-4">
                  <pre className="whitespace-pre-wrap break-all font-mono text-xs text-foreground/80">
                    {config.raw}
                  </pre>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Parsed sections */}
          {config.sections &&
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

      <Separator />
      <p className="text-xs text-muted-foreground">
        Configuration is read-only in the dashboard. Edit{' '}
        <code className="rounded bg-secondary px-1 py-0.5 font-mono">umbra.toml</code> and restart
        the daemon to apply changes.
      </p>
    </motion.div>
  );
}
