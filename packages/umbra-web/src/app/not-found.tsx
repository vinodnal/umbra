import Link from 'next/link';
import { Radio } from 'lucide-react';
import { Button } from '@/components/ui/button';

export default function NotFound() {
  return (
    <div className="flex h-[60vh] flex-col items-center justify-center gap-6 text-center">
      <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-umbra-600/15 ring-1 ring-umbra-500/20">
        <Radio className="h-8 w-8 text-umbra-400" />
      </div>
      <div>
        <p className="font-mono text-5xl font-bold text-umbra-500/40">404</p>
        <h1 className="mt-2 text-xl font-semibold text-foreground">Page not found</h1>
        <p className="mt-1 text-sm text-muted-foreground">This page doesn&apos;t exist in the Umbra dashboard.</p>
      </div>
      <Button asChild variant="umbra">
        <Link href="/">Back to Dashboard</Link>
      </Button>
    </div>
  );
}
