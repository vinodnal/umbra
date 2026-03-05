'use client';

import { useEffect, useState } from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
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
      return updated.slice(-30); // keep last 30 data points (2.5 min)
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stats]);

  if (history.length < 2) {
    return (
      <div className="flex h-40 items-center justify-center text-sm text-slate-600">
        Collecting bandwidth data…
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={160}>
      <AreaChart data={history} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="sentGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#4d6bf0" stopOpacity={0.3} />
            <stop offset="95%" stopColor="#4d6bf0" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="recvGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#34d399" stopOpacity={0.3} />
            <stop offset="95%" stopColor="#34d399" stopOpacity={0} />
          </linearGradient>
        </defs>
        <XAxis
          dataKey="time"
          tick={{ fill: '#64748b', fontSize: 10 }}
          tickLine={false}
          axisLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          tick={{ fill: '#64748b', fontSize: 10 }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v: number) => formatBytes(v)}
          width={60}
        />
        <Tooltip
          contentStyle={{
            backgroundColor: '#0e1117',
            border: '1px solid rgba(255,255,255,0.05)',
            borderRadius: '8px',
            fontSize: '12px',
          }}
          formatter={(value: number, name: string) => [formatBytes(value), name === 'sent' ? '↑ Sent' : '↓ Received']}
          labelStyle={{ color: '#94a3b8' }}
        />
        <Area type="monotone" dataKey="sent"     stroke="#4d6bf0" strokeWidth={2} fill="url(#sentGrad)" dot={false} />
        <Area type="monotone" dataKey="received" stroke="#34d399" strokeWidth={2} fill="url(#recvGrad)" dot={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}
