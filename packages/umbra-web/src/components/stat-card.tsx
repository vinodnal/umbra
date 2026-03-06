'use client';

import { motion } from 'framer-motion';
import { cn } from '@/lib/utils';
import { Card, CardContent } from '@/components/ui/card';
import type { LucideIcon } from 'lucide-react';

interface StatCardProps {
  title: string;
  value: string | number;
  sub?: string;
  icon?: LucideIcon;
  iconColor?: string;
  trend?: { value: number; label: string };
  className?: string;
  index?: number;
}

export function StatCard({
  title,
  value,
  sub,
  icon: Icon,
  iconColor,
  trend,
  className,
  index = 0,
}: StatCardProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay: index * 0.06, ease: 'easeOut' }}
    >
      <Card
        className={cn(
          'group relative overflow-hidden transition-all duration-200 hover:border-umbra-500/30 hover:shadow-[0_0_20px_rgba(77,107,240,0.07)]',
          className,
        )}
      >
        {/* Subtle glow bg */}
        <div className="pointer-events-none absolute -right-4 -top-4 h-16 w-16 rounded-full bg-umbra-500/5 blur-2xl transition-all duration-300 group-hover:bg-umbra-500/10" />

        <CardContent className="p-5">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium uppercase tracking-widest text-muted-foreground">
                {title}
              </p>
              <p className="mt-1.5 truncate text-2xl font-bold text-foreground">{value}</p>
              {sub && <p className="mt-0.5 truncate text-xs text-muted-foreground">{sub}</p>}
              {trend && (
                <p
                  className={cn(
                    'mt-1 text-xs font-medium',
                    trend.value >= 0 ? 'text-emerald-400' : 'text-red-400',
                  )}
                >
                  {trend.value >= 0 ? '↑' : '↓'} {Math.abs(trend.value)}% {trend.label}
                </p>
              )}
            </div>
            {Icon && (
              <span
                className={cn(
                  'shrink-0 rounded-lg p-2.5 transition-transform duration-200 group-hover:scale-110',
                  iconColor ?? 'bg-umbra-600/20',
                )}
              >
                <Icon
                  className={cn('h-5 w-5', iconColor ? '' : 'text-umbra-400')}
                />
              </span>
            )}
          </div>
        </CardContent>
      </Card>
    </motion.div>
  );
}
