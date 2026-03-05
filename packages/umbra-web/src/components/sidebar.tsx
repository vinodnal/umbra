'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  LayoutDashboard,
  Layers,
  Users,
  FileText,
  Settings,
  Key,
  Radio,
  Github,
  Zap,
} from 'lucide-react';
import { cn } from '@/lib/utils';

const NAV_ITEMS = [
  { href: '/',            icon: LayoutDashboard, label: 'Dashboard' },
  { href: '/transports',  icon: Zap,             label: 'Transports' },
  { href: '/sessions',    icon: Users,           label: 'Sessions' },
  { href: '/logs',        icon: FileText,        label: 'Logs' },
  { href: '/config',      icon: Settings,        label: 'Config' },
  { href: '/keys',        icon: Key,             label: 'Keys' },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="fixed left-0 top-0 h-screen w-64 flex flex-col border-r border-white/5 bg-[#0b0d13]">
      {/* Logo */}
      <div className="flex items-center gap-3 px-6 py-5 border-b border-white/5">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-umbra-600/30">
          <Radio className="h-4 w-4 text-umbra-400" />
        </div>
        <span className="text-lg font-semibold tracking-tight text-gradient">
          Umbra
        </span>
        <span className="ml-auto rounded-full bg-umbra-600/20 px-2 py-0.5 text-[10px] font-medium text-umbra-400">
          v0.1
        </span>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto p-3 space-y-1">
        {NAV_ITEMS.map(({ href, icon: Icon, label }) => {
          const active = pathname === href || (href !== '/' && pathname.startsWith(href));
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                'flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-all',
                active
                  ? 'bg-umbra-600/20 text-umbra-300 font-medium'
                  : 'text-slate-400 hover:bg-white/5 hover:text-slate-200',
              )}
            >
              <Icon className={cn('h-4 w-4', active ? 'text-umbra-400' : '')} />
              {label}
            </Link>
          );
        })}
      </nav>

      {/* Footer */}
      <div className="border-t border-white/5 p-4">
        <a
          href="https://github.com/umbra-project/umbra"
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-2 text-xs text-slate-500 hover:text-slate-300 transition-colors"
        >
          <Github className="h-3.5 w-3.5" />
          GitHub
        </a>
      </div>
    </aside>
  );
}
