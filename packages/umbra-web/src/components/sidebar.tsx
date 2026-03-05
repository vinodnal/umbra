'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  LayoutDashboard,
  Users,
  FileText,
  Settings,
  Key,
  Radio,
  Github,
  Zap,
  X,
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

interface SidebarProps {
  /** Whether the sidebar is open on mobile (ignored on md+ screens). */
  isMobileOpen?: boolean;
  /** Called when the user requests closing the mobile sidebar. */
  onMobileClose?: () => void;
}

export function Sidebar({ isMobileOpen = false, onMobileClose }: SidebarProps) {
  const pathname = usePathname();

  return (
    <>
      {/* ── Mobile backdrop ────────────────────────────────────────── */}
      <div
        className={cn(
          'fixed inset-0 z-40 bg-black/60 transition-opacity duration-300 md:hidden',
          isMobileOpen ? 'pointer-events-auto opacity-100' : 'pointer-events-none opacity-0',
        )}
        aria-hidden="true"
        onClick={onMobileClose}
      />

      <aside
        className={cn(
          // Base styles
          'fixed left-0 top-0 z-50 flex h-screen w-64 flex-col border-r border-white/5 bg-[#0b0d13]',
          // Slide transition
          'transition-transform duration-300 ease-in-out',
          // Mobile: hidden by default, shown when isMobileOpen
          isMobileOpen ? 'translate-x-0' : '-translate-x-full',
          // Desktop: always visible
          'md:translate-x-0',
        )}>
      {/* Logo row */}
      <div className="flex items-center gap-3 border-b border-white/5 px-6 py-5">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-umbra-600/30">
          <Radio className="h-4 w-4 text-umbra-400" />
        </div>
        <span className="text-lg font-semibold tracking-tight text-gradient">Umbra</span>
        <span className="ml-auto rounded-full bg-umbra-600/20 px-2 py-0.5 text-[10px] font-medium text-umbra-400">
          v0.1
        </span>
        {/* Close button — mobile only */}
        <button
          onClick={onMobileClose}
          className="ml-1 rounded-lg p-1 text-slate-400 transition-colors hover:bg-white/5 hover:text-slate-200 md:hidden"
          aria-label="Close menu"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1 overflow-y-auto p-3">
        {NAV_ITEMS.map(({ href, icon: Icon, label }) => {
          const active = pathname === href || (href !== '/' && pathname.startsWith(href));
          return (
            <Link
              key={href}
              href={href}
              onClick={onMobileClose}
              className={cn(
                'flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-all',
                active
                  ? 'bg-umbra-600/20 font-medium text-umbra-300'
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
          className="flex items-center gap-2 text-xs text-slate-500 transition-colors hover:text-slate-300"
        >
          <Github className="h-3.5 w-3.5" />
          GitHub
        </a>
      </div>
    </aside>
    </>
  );
}
