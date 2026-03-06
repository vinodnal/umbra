'use client';

import { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Users,
  Clock,
  ArrowDown,
  ArrowUp,
  Activity,
  Search,
  Fingerprint,
  X,
  RefreshCw,
} from 'lucide-react';
import { toast } from 'sonner';
import { api, type Session } from '@/lib/api';
import { formatBytes, formatDuration } from '@/lib/utils';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { useRole } from '@/lib/role-context';

const item = {
  hidden: { opacity: 0, y: 8 },
  show: { opacity: 1, y: 0, transition: { duration: 0.25 } },
  exit: { opacity: 0, scale: 0.97, transition: { duration: 0.15 } },
};

export default function SessionsPage() {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [disconnecting, setDisconnecting] = useState<Set<string>>(new Set());
  const { role } = useRole();
  const isClient = role === 'client';

  const loadSessions = async () => {
    try {
      setSessions(await api.sessions());
      setError('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load sessions');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadSessions();
    const t = setInterval(() => void loadSessions(), 5000);
    return () => clearInterval(t);
  }, []);

  const handleDisconnect = async (sessionId: string) => {
    setDisconnecting((prev) => new Set(prev).add(sessionId));
    try {
      await api.disconnectSession(sessionId);
      toast.success('Session disconnected');
      setSessions((prev) => prev.filter((s) => s.session_id !== sessionId));
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Failed to disconnect session');
    } finally {
      setDisconnecting((prev) => {
        const next = new Set(prev);
        next.delete(sessionId);
        return next;
      });
    }
  };

  const filtered = sessions.filter(
    (s) =>
      !search ||
      s.session_id.includes(search) ||
      s.client_fingerprint.includes(search) ||
      s.transport.includes(search) ||
      s.remote_addr.includes(search),
  );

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
          <h1 className="text-2xl font-bold text-foreground">
            {isClient ? 'Connection' : 'Sessions'}
          </h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {isClient
              ? 'Active tunnel connection to the Umbra server'
              : 'Active authenticated tunnel sessions'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="secondary" className="gap-1">
            <Users className="h-3 w-3" />
            {isClient
              ? `${sessions.length} connection${sessions.length !== 1 ? 's' : ''}`
              : `${sessions.length} session${sessions.length !== 1 ? 's' : ''}`}
          </Badge>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadSessions()}
            disabled={loading}
            className="gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-destructive/20 bg-destructive/5 p-4 text-sm text-destructive">
          {error}
        </div>
      )}

      {/* Search */}
      <div className="relative">
        <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          placeholder="Search by ID, fingerprint, transport…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="pl-9"
        />
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-muted-foreground">
          <Activity className="h-4 w-4 animate-spin" /> Loading…
        </div>
      ) : filtered.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center py-14 text-center">
            <Users className="mb-3 h-10 w-10 text-muted-foreground/30" />
            <p className="text-sm text-muted-foreground">
              {search
                ? isClient
                  ? 'No connection matches your search'
                  : 'No sessions match your search'
                : isClient
                ? 'No active tunnel connection'
                : 'No active sessions'}
            </p>
          </CardContent>
        </Card>
      ) : (
        <AnimatePresence mode="popLayout">
          <motion.div key="session-list" initial="hidden" animate="show" className="space-y-3">
            {filtered.map((s) => (
              <motion.div key={s.session_id} variants={item} layout>
                <Card className="group transition-all duration-200 hover:border-umbra-500/30">
                  <CardContent className="py-4">
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                      {/* Left: ID + meta */}
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="status-dot running" />
                          <span className="font-mono text-sm text-foreground">
                            {s.session_id}
                          </span>
                          <Badge variant="info" className="text-[10px]">
                            {s.transport}
                          </Badge>
                        </div>
                        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                          <span className="flex items-center gap-1">
                            <Fingerprint className="h-3 w-3" />
                            <span className="font-mono">
                              {s.client_fingerprint.slice(0, 16)}…
                            </span>
                          </span>
                          <span className="text-border">·</span>
                          <span>{s.remote_addr}</span>
                        </div>
                      </div>

                      {/* Right: stats + disconnect */}
                      <div className="flex items-center gap-4 text-xs text-muted-foreground">
                        <span className="flex items-center gap-1">
                          <Activity className="h-3 w-3 text-umbra-400" />
                          {s.active_streams} streams
                        </span>
                        <span className="flex items-center gap-1">
                          <ArrowUp className="h-3 w-3 text-umbra-400" />
                          {formatBytes(s.bytes_sent)}
                        </span>
                        <span className="flex items-center gap-1">
                          <ArrowDown className="h-3 w-3 text-emerald-400" />
                          {formatBytes(s.bytes_received)}
                        </span>
                        <span className="flex items-center gap-1">
                          <Clock className="h-3 w-3" />
                          {formatDuration(s.uptime)}
                        </span>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-7 gap-1 px-2 text-xs text-destructive opacity-0 transition-opacity hover:bg-destructive/10 hover:text-destructive group-hover:opacity-100"
                          disabled={disconnecting.has(s.session_id)}
                          onClick={() => void handleDisconnect(s.session_id)}
                        >
                          {disconnecting.has(s.session_id) ? (
                            <RefreshCw className="h-3 w-3 animate-spin" />
                          ) : (
                            <X className="h-3 w-3" />
                          )}
                          Disconnect
                        </Button>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </motion.div>
            ))}
          </motion.div>
        </AnimatePresence>
      )}
    </motion.div>
  );
}
