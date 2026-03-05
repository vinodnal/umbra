import { cn } from '@/lib/utils';
import type { LucideIcon } from 'lucide-react';

interface StatCardProps {
  title: string;
  value: string | number;
  sub?: string;
  icon?: LucideIcon;
  iconColor?: string;
  className?: string;
}

export function StatCard({ title, value, sub, icon: Icon, iconColor, className }: StatCardProps) {
  return (
    <div className={cn('card card-hover p-5', className)}>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">{title}</p>
          <p className="mt-1 text-2xl font-bold text-slate-100">{value}</p>
          {sub && <p className="mt-0.5 text-xs text-slate-500">{sub}</p>}
        </div>
        {Icon && (
          <span className={cn('rounded-lg p-2.5', iconColor ?? 'bg-umbra-600/20')}>
            <Icon className={cn('h-5 w-5', iconColor ? '' : 'text-umbra-400')} />
          </span>
        )}
      </div>
    </div>
  );
}
