'use client';

import { useEffect, useState } from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts';
import type { Stats } from '@/lib/api';
import { formatBytes } from '@/lib/utils';

interface DataPoint {
  time: string;
  sent: number;
  received: number;
}

interface BandwidthChartProps {
  stats: Stats | null;
}

export function BandwidthChart({ stats }: BandwidthChartProps) {
  const [history, setHistory] = useState<DataPoint[]>([]);
  const [prevSent, setPrevSent] = useState(0);
  const [prevReceived, setPrevReceived] = useState(0);

  useEffect(() => {
    if (!stats) return;

    const sentDelta = Math.max(0, stats.bytes_sent - prevSent);
    const recvDelta = Math.max(0, stats.bytes_received - prevReceived);
    setPrevSent(stats.bytes_sent);
    setPrevReceived(stats.bytes_received);

    const now = new Date().toLocaleTimeString('en-US', { hour12: false, timeStyle: 'medium' });

    setHistory((h) => {
      const updated = [...h, { time: now, sent: sentDelta, received: recvDelta }];
      return updated.slice(-30);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stats]);

  if (history.length < 2) {
    return (
      <div className="flex h-44 items-center justify-center text-sm text-muted-foreground">
        <span className="flex items-center gap-2">
          <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-umbra-400" />
          Collecting bandwidth data…
        </span>
      </div>
    );
  }

  return (
    <div>
      {/* Legend */}
      <div className="mb-3 flex items-center gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm bg-umbra-500" />
          Sent
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm bg-emerald-500" />
          Received
        </span>
      </div>

      <ResponsiveContainer width="100%" height={176}>
        <AreaChart data={history} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="sentGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#4d6bf0" stopOpacity={0.35} />
              <stop offset="95%" stopColor="#4d6bf0" stopOpacity={0} />
            </linearGradient>
            <linearGradient id="recvGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#34d399" stopOpacity={0.35} />
              <stop offset="95%" stopColor="#34d399" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="hsl(215 28% 13%)"
            vertical={false}
          />
          <XAxis
            dataKey="time"
            tick={{ fill: 'hsl(215 20% 40%)', fontSize: 10 }}
            tickLine={false}
            axisLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            tick={{ fill: 'hsl(215 20% 40%)', fontSize: 10 }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => formatBytes(v)}
            width={56}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: 'hsl(222 47% 9%)',
              border: '1px solid hsl(215 28% 13%)',
              borderRadius: '10px',
              fontSize: '12px',
              boxShadow: '0 8px 24px rgba(0,0,0,0.4)',
            }}
            itemStyle={{ color: 'hsl(213 31% 75%)' }}
            formatter={(value: number | undefined, name: string) => [
              formatBytes(value ?? 0),
              name === 'sent' ? '↑ Sent' : '↓ Received',
            ]}
            labelStyle={{ color: 'hsl(213 31% 60%)', marginBottom: 4 }}
          />
          <Area
            type="monotone"
            dataKey="sent"
            stroke="#4d6bf0"
            strokeWidth={2}
            fill="url(#sentGrad)"
            dot={false}
            activeDot={{ r: 3, fill: '#4d6bf0', strokeWidth: 0 }}
          />
          <Area
            type="monotone"
            dataKey="received"
            stroke="#34d399"
            strokeWidth={2}
            fill="url(#recvGrad)"
            dot={false}
            activeDot={{ r: 3, fill: '#34d399', strokeWidth: 0 }}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

interface DataPoint {
  time: string;
  sent: number;
  received: number;
}

interface BandwidthChartProps {
  stats: Stats | null;
}
