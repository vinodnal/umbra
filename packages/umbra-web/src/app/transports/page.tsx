'use client';

import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import {
  Zap,
  CheckCircle,
  XCircle,
  Activity,
  ArrowUp,
  ArrowDown,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { api, type Transport, type TunnelStatus } from '@/lib/api';
import { formatBytes } from '@/lib/utils';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';

const container = {
  hidden: {},
  show: { transition: { staggerChildren: 0.07 } },
};
const item = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: 'easeOut' } },
};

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
    <motion.div variants={container} initial="hidden" animate="show" className="space-y-6">
      <motion.div variants={item}>
        <h1 className="text-2xl font-bold text-foreground">Transports</h1>
        <p className="mt-0.5 text-sm text-muted-foreground">Installed transport plugins</p>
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
                      {t.installed ? (
                        <Badge variant="success" className="shrink-0 gap-1 text-[10px]">
                          <CheckCircle className="h-2.5 w-2.5" /> Installed
                        </Badge>
                      ) : (
                        <Badge variant="secondary" className="shrink-0 gap-1 text-[10px]">
                          <XCircle className="h-2.5 w-2.5" /> Not installed
                        </Badge>
                      )}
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
                  </CardContent>
                </Card>
              </motion.div>
            );
          })}
        </motion.div>
      )}
    </motion.div>
  );
}
