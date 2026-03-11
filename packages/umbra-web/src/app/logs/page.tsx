'use client';

import { useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { Download, ScrollText, ChevronDown, Pause, Play } from 'lucide-react';
import { api, type LogEntry } from '@/lib/api';
import { cn } from '@/lib/utils';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';

const LEVEL_STYLES: Record<string, { text: string; badge: 'secondary' | 'warning' | 'destructive' | 'info' }> = {
  debug:    { text: 'text-muted-foreground', badge: 'secondary' },
  info:     { text: 'text-foreground',       badge: 'info' },
  warning:  { text: 'text-amber-400',        badge: 'warning' },
  error:    { text: 'text-red-400',          badge: 'destructive' },
  critical: { text: 'text-red-500',          badge: 'destructive' },
};

const LEVELS = ['all', 'debug', 'info', 'warning', 'error', 'critical'];

export default function LogsPage() {
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [level, setLevel] = useState('all');
  const [source, setSource] = useState('');
  const [autoScroll, setAutoScroll] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const load = async () => {
      try {
        const data = await api.logs(200, level === 'all' ? undefined : level, source || undefined);
        setLogs(data);
        setError('');
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to load logs');
      } finally {
        setLoading(false);
      }
    };
    void load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [level, source]);

  useEffect(() => {
    if (autoScroll) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [logs, autoScroll]);

  const exportLogs = () => {
    const text = logs
      .map((l) => `[${l.timestamp}] [${l.level.toUpperCase()}] ${l.source ?? l.logger ?? ''} ${l.message}`)
      .join('\n');
    const blob = new Blob([text], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `umbra-logs-${Date.now()}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="flex h-[calc(100vh-8rem)] flex-col gap-4"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Logs</h1>
          <p className="mt-0.5 text-sm text-muted-foreground">Real-time log viewer</p>
        </div>
        <div className="flex items-center gap-2">
          {/* Level filter */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="sm" className="gap-1.5 capitalize">
                {level} <ChevronDown className="h-3.5 w-3.5" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {LEVELS.map((l) => (
                <DropdownMenuItem
                  key={l}
                  className={cn('capitalize', level === l && 'text-umbra-400')}
                  onClick={() => setLevel(l)}
                >
                  {l}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          {/* Source filter */}
          <Input
            placeholder="Filter source…"
            value={source}
            onChange={(e) => setSource(e.target.value)}
            className="h-9 w-36 text-xs"
          />

          {/* Auto-scroll toggle */}
          <Button
            variant={autoScroll ? 'umbra' : 'outline'}
            size="sm"
            onClick={() => setAutoScroll((a) => !a)}
            className="gap-1.5"
          >
            {autoScroll ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {autoScroll ? 'Live' : 'Paused'}
          </Button>

          {/* Export */}
          <Button variant="outline" size="sm" onClick={exportLogs} className="gap-1.5">
            <Download className="h-3.5 w-3.5" /> Export
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-destructive/20 bg-destructive/5 p-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {/* Log pane */}
      <Card className="flex-1 overflow-hidden">
        <CardContent className="h-full p-0">
          <div className="scrollbar-thin h-full overflow-y-auto font-mono text-xs">
            {loading ? (
              <div className="flex h-full items-center justify-center gap-2 text-muted-foreground">
                <ScrollText className="h-5 w-5 animate-pulse" /> Loading…
              </div>
            ) : logs.length === 0 ? (
              <div className="flex h-full items-center justify-center text-muted-foreground">
                No log entries found
              </div>
            ) : (
              <table className="w-full border-collapse">
                <tbody>
                  {logs.map((log, i) => {
                    const style = LEVEL_STYLES[log.level] ?? LEVEL_STYLES.info;
                    return (
                      <tr
                        key={`${log.timestamp}-${i}`}
                        className="group border-b border-border/30 hover:bg-secondary/30"
                      >
                        <td className="select-none whitespace-nowrap py-1 pl-4 pr-3 text-muted-foreground/60">
                          {new Date(log.timestamp).toLocaleTimeString('en-US', {
                            hour12: false,
                            hour: '2-digit',
                            minute: '2-digit',
                            second: '2-digit',
                          })}
                        </td>
                        <td className="w-16 whitespace-nowrap py-1 pr-3">
                          <Badge variant={style.badge} className="text-[9px] uppercase">
                            {log.level}
                          </Badge>
                        </td>
                        {(log.source ?? log.logger) && (
                          <td className="whitespace-nowrap py-1 pr-3 text-umbra-400/80">
                            {log.source ?? log.logger}
                          </td>
                        )}
                        <td className={cn('py-1 pr-4', style.text)}>{log.message}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
            <div ref={bottomRef} />
          </div>
        </CardContent>
      </Card>
    </motion.div>
  );
}
