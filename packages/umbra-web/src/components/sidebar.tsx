'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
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
  ExternalLink,
  Link2,
  Fingerprint,
  Server,
  MonitorSmartphone,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { APP_VERSION, GITHUB_REPO_URL } from '@/lib/constants';
import { Separator } from '@/components/ui/separator';
import { useRole } from '@/lib/role-context';
import { ApiEndpointSwitcher } from './api-endpoint-switcher';

const SERVER_NAV_ITEMS = [
  { href: '/',           icon: LayoutDashboard, label: 'Dashboard' },
  { href: '/transports', icon: Zap,             label: 'Transports' },
  { href: '/sessions',   icon: Users,           label: 'Sessions' },
  { href: '/logs',       icon: FileText,        label: 'Logs' },
  { href: '/config',     icon: Settings,        label: 'Config' },
  { href: '/keys',       icon: Key,             label: 'Keys' },
];

const CLIENT_NAV_ITEMS = [
  { href: '/',           icon: LayoutDashboard, label: 'Dashboard' },
  { href: '/transports', icon: Zap,             label: 'Transports' },
  { href: '/sessions',   icon: Link2,           label: 'Connection' },
  { href: '/logs',       icon: FileText,        label: 'Logs' },
  { href: '/config',     icon: Settings,        label: 'Config' },
  { href: '/keys',       icon: Fingerprint,     label: 'Peer Identity' },
];

interface SidebarProps {
  isMobileOpen?: boolean;
  onMobileClose?: () => void;
}

export function Sidebar({ isMobileOpen = false, onMobileClose }: SidebarProps) {
  const pathname = usePathname();
  const { role } = useRole();
  const NAV_ITEMS = role === 'client' ? CLIENT_NAV_ITEMS : SERVER_NAV_ITEMS;

  return (
    <>
      {/* Mobile backdrop */}
      <AnimatePresence>
        {isMobileOpen && (
          <motion.div
            key="backdrop"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="fixed inset-0 z-40 bg-black/70 backdrop-blur-sm md:hidden"
            aria-hidden="true"
            onClick={onMobileClose}
          />
        )}
      </AnimatePresence>

      <aside
        className={cn(
          'fixed left-0 top-0 z-50 flex h-screen w-64 flex-col',
          'border-r border-border bg-card/80 backdrop-blur-xl',
          'transition-transform duration-300 ease-in-out',
          isMobileOpen ? 'translate-x-0' : '-translate-x-full',
          'md:translate-x-0',
        )}
      >
        {/* Logo */}
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-umbra-600/30 ring-1 ring-umbra-500/20">
            <Radio className="h-4 w-4 text-umbra-400" />
          </div>
          <div className="flex flex-col">
            <span className="text-sm font-bold tracking-tight text-gradient">Umbra</span>
            <span className="text-[10px] text-muted-foreground">Tunnel Manager</span>
          </div>
          <div className="ml-auto flex flex-col items-end gap-1">
            <span className="rounded-full bg-umbra-600/15 px-2 py-0.5 text-[10px] font-medium text-umbra-400 ring-1 ring-umbra-500/20">
              v{APP_VERSION}
            </span>
            {role && (
              <span
                className={cn(
                  'flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[9px] font-semibold uppercase tracking-wide ring-1',
                  role === 'server'
                    ? 'bg-blue-500/10 text-blue-400 ring-blue-500/20'
                    : 'bg-emerald-500/10 text-emerald-400 ring-emerald-500/20',
                )}
              >
                {role === 'server' ? (
                  <Server className="mr-0.5 h-2.5 w-2.5" />
                ) : (
                  <MonitorSmartphone className="mr-0.5 h-2.5 w-2.5" />
                )}
                {role}
              </span>
            )}
          </div>
          <button
            onClick={onMobileClose}
            className="ml-1 rounded-lg p-1 text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground md:hidden"
            aria-label="Close menu"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <Separator />

        {/* Navigation */}
        <nav className="flex-1 space-y-0.5 overflow-y-auto p-3">
          <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground/60">
            Navigation
          </p>
          {NAV_ITEMS.map(({ href, icon: Icon, label }, i) => {
            const active = pathname === href || (href !== '/' && pathname.startsWith(href));
            return (
              <motion.div
                key={href}
                initial={{ opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.2, delay: i * 0.04 }}
              >
                <Link
                  href={href}
                  onClick={onMobileClose}
                  className={cn(
                    'group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-all duration-150',
                    active
                      ? 'bg-umbra-600/20 font-medium text-umbra-300'
                      : 'text-muted-foreground hover:bg-secondary hover:text-foreground',
                  )}
                >
                  {active && (
                    <motion.span
                      layoutId="active-nav-pill"
                      className="absolute inset-0 rounded-lg bg-umbra-600/20"
                      transition={{ type: 'spring', bounce: 0.2, duration: 0.4 }}
                    />
                  )}
                  <Icon
                    className={cn(
                      'relative h-4 w-4 shrink-0 transition-colors',
                      active ? 'text-umbra-400' : 'group-hover:text-foreground',
                    )}
                  />
                  <span className="relative">{label}</span>
                </Link>
              </motion.div>
            );
          })}
        </nav>

        <Separator />

        {/* Footer */}
        <div className="space-y-2 p-4">
          <ApiEndpointSwitcher />
          <a
            href={GITHUB_REPO_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
          >
            <Github className="h-3.5 w-3.5" />
            GitHub
            <ExternalLink className="ml-auto h-3 w-3 opacity-50" />
          </a>
        </div>
      </aside>
    </>
  );
}
