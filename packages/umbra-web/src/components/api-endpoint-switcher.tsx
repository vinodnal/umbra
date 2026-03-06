'use client';

/**
 * ApiEndpointSwitcher — lets the user point the dashboard at any running
 * Umbra daemon API (e.g. switch from the server API at :8081 to the client
 * API at :8082 in dev, or enter any remote host in prod).
 *
 * The current URL override is persisted in localStorage('umbra_api_url').
 * An empty value means "use the default proxied path" (/api/umbra/…).
 */

import { useState } from 'react';
import { Globe, Check, ChevronDown } from 'lucide-react';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useRole } from '@/lib/role-context';
import { cn } from '@/lib/utils';

/** Common quick-connect targets shown as one-click presets. */
const PRESETS = [
  { label: 'Server (dev :8081)', url: 'http://localhost:8081' },
  { label: 'Client (dev :8082)', url: 'http://localhost:8082' },
  { label: 'Default proxy', url: '' },
];

export function ApiEndpointSwitcher() {
  const { apiUrlOverride, setApiUrlOverride, role, loading } = useRole();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState('');

  const displayLabel = apiUrlOverride
    ? (() => {
        try {
          const u = new URL(apiUrlOverride);
          return u.host;
        } catch {
          return apiUrlOverride;
        }
      })()
    : 'default';

  const handleOpen = () => {
    setDraft(apiUrlOverride);
    setOpen(true);
  };

  const apply = (url: string) => {
    setApiUrlOverride(url);
    setOpen(false);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <button
          onClick={handleOpen}
          className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
          title="Switch API endpoint"
        >
          <Globe className="h-3.5 w-3.5 shrink-0" />
          <span className="min-w-0 flex-1 truncate text-left font-mono">{displayLabel}</span>
          {!loading && role && (
            <span
              className={cn(
                'shrink-0 rounded-full px-1.5 py-0.5 text-[9px] font-semibold uppercase',
                role === 'server'
                  ? 'bg-blue-500/15 text-blue-400'
                  : 'bg-emerald-500/15 text-emerald-400',
              )}
            >
              {role}
            </span>
          )}
          <ChevronDown className="h-3 w-3 shrink-0 opacity-50" />
        </button>
      </DialogTrigger>

      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-sm">
            <Globe className="h-4 w-4 text-umbra-400" />
            Switch API Endpoint
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-4 pt-1">
          {/* Quick presets */}
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Quick connect</Label>
            <div className="space-y-1">
              {PRESETS.map((p) => (
                <button
                  key={p.label}
                  onClick={() => apply(p.url)}
                  className={cn(
                    'flex w-full items-center justify-between rounded-md px-3 py-2 text-xs transition-colors hover:bg-secondary',
                    (p.url === apiUrlOverride || (!p.url && !apiUrlOverride)) &&
                      'bg-umbra-600/15 text-umbra-300',
                  )}
                >
                  <span>{p.label}</span>
                  {(p.url === apiUrlOverride || (!p.url && !apiUrlOverride)) && (
                    <Check className="h-3.5 w-3.5 text-umbra-400" />
                  )}
                </button>
              ))}
            </div>
          </div>

          {/* Custom URL input */}
          <div className="space-y-1.5">
            <Label htmlFor="api-url-input" className="text-xs text-muted-foreground">
              Custom URL
            </Label>
            <div className="flex gap-2">
              <Input
                id="api-url-input"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && apply(draft)}
                placeholder="http://localhost:8081"
                className="font-mono text-xs"
              />
              <Button size="sm" onClick={() => apply(draft)} className="shrink-0">
                Connect
              </Button>
            </div>
            <p className="text-[10px] text-muted-foreground">
              Leave empty to use the default proxied path.
            </p>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
