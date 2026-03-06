'use client';

import { useState, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Menu, Radio } from 'lucide-react';
import { Sidebar } from './sidebar';

interface DashboardShellProps {
  children: React.ReactNode;
}

export function DashboardShell({ children }: DashboardShellProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const openSidebar = useCallback(() => setSidebarOpen(true), []);
  const closeSidebar = useCallback(() => setSidebarOpen(false), []);

  return (
    <>
      <Sidebar isMobileOpen={sidebarOpen} onMobileClose={closeSidebar} />

      {/* Mobile top bar */}
      <div className="fixed inset-x-0 top-0 z-30 flex h-14 items-center gap-3 border-b border-border bg-background/80 px-4 backdrop-blur-md md:hidden">
        <button
          onClick={openSidebar}
          className="rounded-lg p-2 text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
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

      {/* Main content */}
      <main className="min-h-screen flex-1 overflow-y-auto pt-14 md:ml-64 md:pt-0">
        <AnimatePresence mode="wait">
          <motion.div
            key="page-content"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25, ease: 'easeOut' }}
            className="mx-auto max-w-6xl p-4 md:p-8"
          >
            {children}
          </motion.div>
        </AnimatePresence>
      </main>
    </>
  );
}
