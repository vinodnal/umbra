'use client';

import { useEffect, useState, useCallback, useRef } from 'react';
import { motion, type Variants } from 'framer-motion';
import {
  Activity,
  ArrowDown,
  ArrowUp,
  Cpu,
  Users,
  Zap,
  RefreshCw,
  ShieldCheck,
  Clock,
  Square,
  Play,
  Globe,
  RotateCcw,
  Link2,
  KeyRound,
  AlertTriangle,
} from 'lucide-react';
import { toast } from 'sonner';
import { api, type TunnelStatus, type Stats, connectEventStream } from '@/lib/api';
import { formatBytes, formatDuration, statusDotClass, statusColor } from '@/lib/utils';
import { StatCard } from '@/components/stat-card';
import { BandwidthChart } from '@/components/bandwidth-chart';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Separator } from '@/components/ui/separator';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';

const container: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.06 } },
};
const item: Variants = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: 'easeOut' } },
};

export default function DashboardPage() {
  const [status, setStatus] = useState<TunnelStatus | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [starting, setStarting] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [confirmDialog, setConfirmDialog] = useState<{
    open: boolean;
    title: string;
    description: string;
    onConfirm: () => void;
  }>({ open: false, title: '', description: '', onConfirm: () => {} });

  const refresh = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true);
    try {
      const [s, st] = await Promise.all([api.status(), api.stats()]);
      setStatus(s);
      setStats(st);
      setError('');
      if (manual) toast.success('Dashboard refreshed');
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'Cannot reach Umbra API';
      setError(msg);
      if (manual) toast.error(msg);
    } finally {
      setLoading(false);
      if (manual) setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 5000);
    return () => clearInterval(timer);
  }, [refresh]);

  // WebSocket live updates — supplements the 5-second poll
  useEffect(() => {
    const disconnect = connectEventStream(
      (event) => {
        const type = event.type as string;
        if (type === 'status_update') {
          setStatus((prev) =>
            prev
              ? {
                  ...prev,
                  state: (event.state as string) ?? prev.state,
                  active_sessions: (event.active_sessions as number) ?? prev.active_sessions,
                  active_streams: (event.active_streams as number) ?? prev.active_streams,
                  bytes_sent: (event.bytes_sent as number) ?? prev.bytes_sent,
                  bytes_received: (event.bytes_received as number) ?? prev.bytes_received,
                }
              : prev,
          );
        } else if (type === 'daemon_stopping' || type === 'daemon_restarting') {
          setStatus((prev) => (prev ? { ...prev, state: 'stopping' } : prev));
        }
      },
      () => setWsConnected(false),
    );
    setWsConnected(true);
    return disconnect;
  }, []);

  const stopDaemon = async () => {
    setConfirmDialog({
      open: true,
      title: 'Stop daemon',
      description: 'Send a stop signal to the Umbra daemon? Active sessions will be terminated.',
      onConfirm: async () => {
        setStopping(true);
        try {
          const r = await api.stop();
          toast.success(r.message ?? 'Stop signal sent');
          setTimeout(() => void refresh(), 2000);
        } catch (e) {
          toast.error(e instanceof Error ? e.message : 'Failed to stop daemon');
        } finally {
          setStopping(false);
        }
      },
    });
  };

  const restartDaemon = async () => {
    setConfirmDialog({
      open: true,
      title: 'Restart daemon',
      description: 'Restart the Umbra daemon? It will briefly stop and come back up automatically.',
      onConfirm: async () => {
        setRestarting(true);
        try {
          const r = await api.restart();
          toast.success(r.message ?? 'Restarting…');
          setTimeout(() => void refresh(), 4000);
        } catch (e) {
          toast.error(e instanceof Error ? e.message : 'Failed to restart daemon');
        } finally {
          setRestarting(false);
        }
      },
    });
  };

  const startDaemon = async () => {
    setStarting(true);
    try {
      const r = await api.start();
      toast.info(r.message ?? 'Start requested');
      setTimeout(() => void refresh(), 2000);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Failed to start daemon');
    } finally {
      setStarting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center gap-2 text-muted-foreground">
        <Activity className="h-5 w-5 animate-spin" />
        Connecting to Umbra API…
      </div>
    );
  }

  if (error) {
    return (
      <motion.div
        initial={{ opacity: 0, scale: 0.97 }}
        animate={{ opacity: 1, scale: 1 }}
        className="rounded-xl border border-destructive/20 bg-destructive/5 p-8 text-center"
      >
        <ShieldCheck className="mx-auto mb-3 h-8 w-8 text-destructive/60" />
        <p className="font-medium text-destructive">Connection Error</p>
        <p className="mt-1 text-sm text-muted-foreground">{error}</p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void refresh(true)}
          className="mt-4 border-destructive/20 text-destructive hover:bg-destructive/10"
        >
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Retry
        </Button>
      </motion.div>
    );
  }

  const state = status?.state ?? 'stopped';
  const isClient = (status?.mode ?? 'server') === 'client';
  const isRunning = state === 'running';
  const isStopped = state === 'stopped' || state === 'failed';

  const stateBadgeVariant = (s: string) => {
    switch (s.toLowerCase()) {
      case 'running': return 'success' as const;
      case 'starting': return 'warning' as const;
      case 'failed': return 'destructive' as const;
      default: return 'secondary' as const;
    }
  };

  return (
    <>
      {/* Confirmation dialog — replaces browser confirm() */}
      <Dialog
        open={confirmDialog.open}
        onOpenChange={(open) => setConfirmDialog((d) => ({ ...d, open }))}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-400" />
              {confirmDialog.title}
            </DialogTitle>
            <DialogDescription>{confirmDialog.description}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setConfirmDialog((d) => ({ ...d, open: false }))}
            >
              Cancel
            </Button>
            <Button
              variant="destructive"
              size="sm"
              onClick={() => {
                setConfirmDialog((d) => ({ ...d, open: false }));
                void confirmDialog.onConfirm();
              }}
            >
              Confirm
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <motion.div variants={container} initial="hidden" animate="show" className="space-y-8">
      {/* Page header */}
      <motion.div variants={item} className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Dashboard</h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {isClient ? 'Client tunnel status & proxy listeners' : 'Real-time Umbra tunnel overview'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2 text-sm">
            <span className={statusDotClass(state)} />
            <span className={`font-medium capitalize ${statusColor(state)}`}>{state}</span>
            {stats?.uptime_seconds ? (
              <>
                <Separator orientation="vertical" className="h-3.5" />
                <span className="flex items-center gap-1 text-xs text-muted-foreground">
                  <Clock className="h-3 w-3" />
                  {formatDuration(stats.uptime_seconds)}
                </span>
              </>
            ) : null}
            {wsConnected && (
              <>
                <Separator orientation="vertical" className="h-3.5" />
                <span className="flex items-center gap-1 text-xs text-emerald-400/80">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
                  Live
                </span>
              </>
            )}
          </div>
          {isStopped && (
            <Button
              variant="umbra"
              size="sm"
              onClick={() => void startDaemon()}
              disabled={starting}
              className="gap-1.5"
            >
              <Play className="h-3.5 w-3.5" />
              {starting ? 'Starting…' : isClient ? 'Reconnect' : 'Start'}
            </Button>
          )}
          {isRunning && (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void restartDaemon()}
                disabled={restarting || stopping}
                className="gap-1.5 border-amber-500/30 text-amber-400 hover:bg-amber-500/10"
              >
                <RotateCcw className={`h-3.5 w-3.5 ${restarting ? 'animate-spin' : ''}`} />
                {restarting ? 'Restarting…' : 'Restart'}
              </Button>
              <Button
                variant="destructive"
                size="sm"
                onClick={() => void stopDaemon()}
                disabled={stopping}
                className="gap-1.5"
              >
                <Square className="h-3.5 w-3.5" />
                {stopping ? 'Stopping…' : 'Stop'}
              </Button>
            </>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => void refresh(true)}
            disabled={refreshing}
            className="gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh
          </Button>
        </div>
      </motion.div>

      {/* Stat cards */}
      <motion.div variants={item} className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        {isClient ? (
          <StatCard
            title="SOCKS5 Proxy"
            value={status?.socks_listen ?? '—'}
            sub="local proxy listen"
            icon={Globe}
            index={0}
          />
        ) : (
          <StatCard
            title="Active Sessions"
            value={status?.active_sessions ?? 0}
            sub="authenticated clients"
            icon={Users}
            index={0}
          />
        )}
        <StatCard
          title="Active Streams"
          value={status?.active_streams ?? 0}
          sub="multiplexed flows"
          icon={Activity}
          index={1}
        />
        <StatCard
          title="Data Sent"
          value={stats ? formatBytes(stats.bytes_sent) : '—'}
          sub="total outbound"
          icon={ArrowUp}
          iconColor="bg-emerald-500/10 text-emerald-400"
          index={2}
        />
        <StatCard
          title="Data Received"
          value={stats ? formatBytes(stats.bytes_received) : '—'}
          sub="total inbound"
          icon={ArrowDown}
          iconColor="bg-blue-500/10 text-blue-400"
          index={3}
        />
      </motion.div>

      {/* Client connection info strip */}
      {isClient && (
        <motion.div variants={item}>
          <Card className="border-umbra-500/20 bg-umbra-600/5">
            <CardContent className="py-4">
              <div className="flex flex-wrap items-center gap-6 text-xs">
                {status?.http_listen && (
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <Globe className="h-3.5 w-3.5 text-umbra-400" />
                    <span className="text-foreground/70">HTTP proxy</span>
                    <code className="rounded bg-secondary px-1.5 py-0.5 font-mono text-foreground">
                      {status.http_listen}
                    </code>
                  </span>
                )}
                <span className="flex items-center gap-1.5 text-muted-foreground">
                  <RotateCcw className="h-3.5 w-3.5 text-amber-400" />
                  <span className="text-foreground/70">Reconnects</span>
                  <span className="font-mono font-semibold text-foreground">
                    {status?.reconnect_attempts ?? 0}
                  </span>
                </span>
                {status?.server_peer_key_b64 && (
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <KeyRound className="h-3.5 w-3.5 text-umbra-400" />
                    <span className="text-foreground/70">Server peer</span>
                    <code className="max-w-[160px] truncate rounded bg-secondary px-1.5 py-0.5 font-mono text-foreground">
                      {status.server_peer_key_b64.replace('base64:', '').slice(0, 24)}…
                    </code>
                  </span>
                )}
                <span className="flex items-center gap-1.5 text-muted-foreground">
                  <Link2 className="h-3.5 w-3.5 text-umbra-400" />
                  <span className="text-foreground/70">Tunnel</span>
                  <span className={`font-semibold capitalize ${
                    state === 'running' ? 'text-emerald-400' :
                    state === 'reconnecting' ? 'text-amber-400' : 'text-slate-400'
                  }`}>{state}</span>
                </span>
              </div>
            </CardContent>
          </Card>
        </motion.div>
      )}

      {/* Bandwidth chart */}
      <motion.div variants={item}>
        <Card className="hover:border-border/80">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm font-semibold">Bandwidth Over Time</CardTitle>
              <span className="text-xs text-muted-foreground">Updates every 5s</span>
            </div>
          </CardHeader>
          <CardContent>
            <BandwidthChart stats={stats} />
          </CardContent>
        </Card>
      </motion.div>

      {/* Transports + Quick stats row */}
      <motion.div variants={item} className="grid gap-4 lg:grid-cols-3">
        {/* Active transports */}
        <div className="lg:col-span-2">
          <Card className="h-full">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <CardTitle className="text-sm font-semibold">Active Transports</CardTitle>
                <Badge variant="secondary" className="text-[10px]">
                  {status?.transports?.length ?? 0} active
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-2">
              {(status?.transports?.length ?? 0) === 0 ? (
                <p className="py-6 text-center text-sm text-muted-foreground">
                  No active transports
                </p>
              ) : (
                status!.transports.map((t, i) => (
                  <motion.div
                    key={t.name}
                    initial={{ opacity: 0, x: -6 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: i * 0.05 }}
                    className="flex items-center gap-4 rounded-lg border border-border/50 bg-secondary/30 px-4 py-3 transition-colors hover:bg-secondary/50"
                  >
                    <Zap className="h-4 w-4 shrink-0 text-umbra-400" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-mono text-sm font-medium text-foreground">
                        {t.name}
                      </p>
                      <p className="text-xs text-muted-foreground">{t.status}</p>
                    </div>
                    <div className="shrink-0 text-right text-xs text-muted-foreground">
                      <div className="flex items-center gap-1">
                        <ArrowUp className="h-3 w-3 text-umbra-400" />
                        {formatBytes(t.bytes_sent)}
                      </div>
                      <div className="flex items-center gap-1">
                        <ArrowDown className="h-3 w-3 text-emerald-400" />
                        {formatBytes(t.bytes_received)}
                      </div>
                    </div>
                    {t.latency_ms !== null && (
                      <div className="shrink-0 text-right text-xs">
                        <span className="font-mono text-amber-400">
                          {t.latency_ms.toFixed(1)}ms
                        </span>
                      </div>
                    )}
                  </motion.div>
                ))
              )}
            </CardContent>
          </Card>
        </div>

        {/* System info */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold">
              <Cpu className="h-4 w-4 text-umbra-400" />
              System Info
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {[
              { label: 'State', value: state, el: (
                  <Badge variant={stateBadgeVariant(state)} className="capitalize text-xs">
                    {state}
                  </Badge>
                ),
              },
              ...(!isClient ? [{ label: 'Total Sessions', value: String(stats?.total_sessions ?? 0) }] : []),
              ...(isClient ? [{ label: 'Reconnects', value: String(status?.reconnect_attempts ?? 0) }] : []),
              {
                label: 'Uptime',
                value: stats?.uptime_seconds ? formatDuration(stats.uptime_seconds) : '—',
              },
              { label: 'Sent (total)', value: stats?.bytes_sent_human ?? '—' },
              { label: 'Received (total)', value: stats?.bytes_received_human ?? '—' },
            ].map(({ label, value, el }) => (
              <div
                key={label}
                className="flex items-center justify-between rounded-md px-1 py-1.5 text-sm"
              >
                <span className="text-muted-foreground">{label}</span>
                {el ?? <span className="font-mono text-foreground">{value}</span>}
              </div>
            ))}
          </CardContent>
        </Card>
      </motion.div>
    </motion.div>
    </>
  );
}
