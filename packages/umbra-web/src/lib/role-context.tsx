'use client';

/**
 * RoleContext — detects whether the connected Umbra daemon is a "client" or
 * "server" by reading GET /api/v1/status.mode.
 *
 * The ApiEndpointSwitcher writes a new URL to localStorage('umbra_api_url'),
 * then calls refreshRole() to re-detect the role from the new endpoint.
 */

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api } from './api';

export type DaemonRole = 'server' | 'client' | null;

interface RoleContextValue {
  /** "server", "client", or null while loading / unreachable */
  role: DaemonRole;
  /** The raw API base override stored in localStorage (empty string = default) */
  apiUrlOverride: string;
  /** Set a new direct API base URL (e.g. "http://localhost:8082").
   *  Pass an empty string to revert to the default proxy path. */
  setApiUrlOverride: (url: string) => void;
  /** Re-fetch the status to update the role (e.g. after URL change) */
  refreshRole: () => Promise<void>;
  loading: boolean;
}

const RoleContext = createContext<RoleContextValue>({
  role: null,
  apiUrlOverride: '',
  setApiUrlOverride: () => {},
  refreshRole: async () => {},
  loading: true,
});

export function RoleProvider({ children }: { children: React.ReactNode }) {
  const [role, setRole] = useState<DaemonRole>(null);
  const [loading, setLoading] = useState(true);
  const [apiUrlOverride, setApiUrlOverrideState] = useState('');

  const fetchRole = useCallback(async () => {
    try {
      const status = await api.status();
      setRole((status.mode === 'client' ? 'client' : 'server') as DaemonRole);
    } catch {
      setRole(null);
    }
  }, []);

  const refreshRole = useCallback(async () => {
    setLoading(true);
    await fetchRole();
    setLoading(false);
  }, [fetchRole]);

  const setApiUrlOverride = useCallback(
    (url: string) => {
      const trimmed = url.trim().replace(/\/+$/, '');
      if (trimmed) {
        localStorage.setItem('umbra_api_url', trimmed);
      } else {
        localStorage.removeItem('umbra_api_url');
      }
      setApiUrlOverrideState(trimmed);
      // Re-detect role from the new endpoint
      void refreshRole();
    },
    [refreshRole],
  );

  // Initialise from localStorage on mount
  useEffect(() => {
    const stored = localStorage.getItem('umbra_api_url') ?? '';
    setApiUrlOverrideState(stored);
    void fetchRole().finally(() => setLoading(false));
  }, [fetchRole]);

  return (
    <RoleContext.Provider value={{ role, apiUrlOverride, setApiUrlOverride, refreshRole, loading }}>
      {children}
    </RoleContext.Provider>
  );
}

export function useRole() {
  return useContext(RoleContext);
}
