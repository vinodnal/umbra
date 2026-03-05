'use client';

import { useState, useCallback } from 'react';
import { Menu, Radio } from 'lucide-react';
import { Sidebar } from './sidebar';

interface DashboardShellProps {
  children: React.ReactNode;
}

/**
 * Client shell that owns mobile sidebar toggle state.
 * On mobile (<md): sidebar is hidden by default, toggled via hamburger.
 * On desktop (≥md): sidebar is always visible.
 */
export function DashboardShell({ children }: DashboardShellProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const openSidebar = useCallback(() => setSidebarOpen(true), []);
  const closeSidebar = useCallback(() => setSidebarOpen(false), []);

  return (
    <>
      <Sidebar isMobileOpen={sidebarOpen} onMobileClose={closeSidebar} />

      {/* ── Mobile top bar (hidden on md+) ─────────────────────────── */}
      <div className="fixed top-0 inset-x-0 z-30 flex h-14 items-center gap-3 border-b border-white/5 bg-[#0b0d13] px-4 md:hidden">
        <button
          onClick={openSidebar}
          className="rounded-lg p-2 text-slate-400 transition-colors hover:bg-white/5 hover:text-slate-200"
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div className="flex items-center gap-2">
          <div className="flex h-6 w-6 items-center justify-center rounded-md bg-umbra-600/30">
            <Radio className="h-3.5 w-3.5 text-umbra-400" />
          </div>
          <span className="text-sm font-semibold tracking-tight text-gradient">Umbra</span>
        </div>
      </div>

      {/* ── Main content ───────────────────────────────────────────── */}
      {/*  mt-14 on mobile accounts for the fixed top bar             */}
      <main className="min-h-screen flex-1 overflow-y-auto pt-14 md:ml-64 md:pt-0">
        <div className="mx-auto max-w-6xl p-4 md:p-8">{children}</div>
      </main>
    </>
  );
}
