'use client';

import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Copy, Check, KeyRound, ShieldCheck, Fingerprint, Users } from 'lucide-react';
import { toast } from 'sonner';
import { api, type PublicKeyInfo } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Separator } from '@/components/ui/separator';
import { ScrollArea } from '@/components/ui/scroll-area';
import { useRole } from '@/lib/role-context';

function CopyButton({ text, label = 'Copy' }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    toast.success('Copied to clipboard');
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <Button variant="ghost" size="sm" onClick={copy} className="h-7 gap-1 px-2 text-xs">
      {copied ? (
        <Check className="h-3.5 w-3.5 text-emerald-400" />
      ) : (
        <Copy className="h-3.5 w-3.5" />
      )}
      {label}
    </Button>
  );
}

const container = {
  hidden: {},
  show: { transition: { staggerChildren: 0.08 } },
};
const item = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.3 } },
};

export default function KeysPage() {
  const [keyInfo, setKeyInfo] = useState<PublicKeyInfo | null>(null);
  const [serverPeerKey, setServerPeerKey] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const { role } = useRole();
  const isClient = role === 'client';

  useEffect(() => {
    const fetches: Promise<void>[] = [
      api
        .publicKey()
        .then(setKeyInfo)
        .catch((e: unknown) =>
          setError(e instanceof Error ? e.message : 'Failed to load key'),
        ),
    ];
    // For client mode, also fetch status to get the server peer key
    if (isClient) {
      fetches.push(
        api
          .status()
          .then((s) => setServerPeerKey(s.server_peer_key_b64))
          .catch(() => {/* non-fatal */}),
      );
    }
    Promise.all(fetches).finally(() => setLoading(false));
  }, [isClient]);

  return (
    <motion.div variants={container} initial="hidden" animate="show" className="space-y-6">
      <motion.div variants={item}>
        <h1 className="text-2xl font-bold text-foreground">
          {isClient ? 'Peer Identity' : 'Keys'}
        </h1>
        <p className="mt-0.5 text-sm text-muted-foreground">
          {isClient
            ? 'Your client identity and trusted server key'
            : 'Node identity and cryptographic keys'}
        </p>
      </motion.div>

      {error && (
        <motion.div
          variants={item}
          className="rounded-xl border border-destructive/20 bg-destructive/5 p-4 text-sm text-destructive"
        >
          {error}
        </motion.div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-muted-foreground">
          <KeyRound className="h-4 w-4 animate-pulse" /> Loading…
        </div>
      ) : keyInfo ? (
        <div className="space-y-4">
          {/* Public Key */}
          <motion.div variants={item}>
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <KeyRound className="h-4 w-4 text-umbra-400" />
                  {isClient ? 'My Identity' : 'Public Key'}
                </CardTitle>
                <CardDescription>
                  {isClient
                    ? 'Your Noise IK X25519 client key — share with the server operator'
                    : 'Noise IK / X25519 — share with trusted clients'}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex items-start justify-between gap-2 rounded-lg bg-black/40 px-4 py-3">
                  <code className="flex-1 break-all font-mono text-xs text-foreground/90">
                    {keyInfo.public_key_b64}
                  </code>
                  <CopyButton text={keyInfo.public_key_b64} />
                </div>
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Badge variant="info" className="text-[10px]">{keyInfo.key_type}</Badge>
                  <span>
                    {isClient
                      ? 'This key is your client identity for Noise IK mutual authentication.'
                      : 'This key is the server identity for Noise IK mutual authentication.'}
                  </span>
                </div>
              </CardContent>
            </Card>
          </motion.div>

          {/* Fingerprint */}
          {keyInfo.fingerprint && (
            <motion.div variants={item}>
              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Fingerprint className="h-4 w-4 text-umbra-400" />
                    Fingerprint
                  </CardTitle>
                  <CardDescription>BLAKE2s/256 — use for out-of-band verification</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="flex items-center gap-2 rounded-lg bg-black/40 px-4 py-3">
                    <code className="flex-1 font-mono text-xs text-foreground/90">
                      {keyInfo.fingerprint}
                    </code>
                    <CopyButton text={keyInfo.fingerprint} />
                  </div>
                </CardContent>
              </Card>
            </motion.div>
          )}

          {/* Server peer key — client mode only */}
          {isClient && serverPeerKey && (
            <motion.div variants={item}>
              <Card className="border-umbra-500/20">
                <CardHeader className="pb-3">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <ShieldCheck className="h-4 w-4 text-umbra-400" />
                    Trusted Server
                  </CardTitle>
                  <CardDescription>The server public key this client is configured to trust</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex items-start justify-between gap-2 rounded-lg bg-black/40 px-4 py-3">
                    <code className="flex-1 break-all font-mono text-xs text-foreground/90">
                      {serverPeerKey}
                    </code>
                    <CopyButton text={serverPeerKey} />
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Configured via <code className="rounded bg-secondary px-1 py-0.5 font-mono">client.server_public_key</code> in umbra.toml
                  </p>
                </CardContent>
              </Card>
            </motion.div>
          )}

          {/* Allowed clients list — server mode only */}
          {!isClient && (keyInfo.allowed_clients?.length ?? 0) > 0 && (
            <motion.div variants={item}>
              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="flex items-center justify-between text-sm">
                    <span className="flex items-center gap-2">
                      <Users className="h-4 w-4 text-umbra-400" />
                      Allowed Clients
                    </span>
                    <Badge variant="secondary">{keyInfo.allowed_clients.length}</Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <ScrollArea className="h-40">
                    <div className="space-y-1.5">
                      {keyInfo.allowed_clients.map((fp, i) => (
                        <div
                          key={`${fp}-${i}`}
                          className="flex items-center justify-between rounded-md bg-secondary/40 px-3 py-2"
                        >
                          <code className="font-mono text-xs text-foreground/80">{fp}</code>
                          <CopyButton text={fp} label="" />
                        </div>
                      ))}
                    </div>
                  </ScrollArea>
                </CardContent>
              </Card>
            </motion.div>
          )}

          {/* Protocol info */}
          <motion.div variants={item}>
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <ShieldCheck className="h-4 w-4 text-umbra-400" />
                  Protocol
                </CardTitle>
              </CardHeader>
              <CardContent>
                <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-xs">
                  {[
                    ['Handshake', 'Noise_IK_25519_ChaChaPoly_BLAKE2s'],
                    ['DH', 'Curve25519'],
                    ['Encryption', 'ChaCha20-Poly1305'],
                    ['Hash', 'BLAKE2s'],
                  ].map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-muted-foreground">{k}</dt>
                      <dd className="font-mono text-foreground/90">{v}</dd>
                    </div>
                  ))}
                </dl>
              </CardContent>
            </Card>
          </motion.div>

          <Separator />
          <p className="text-xs text-muted-foreground">
            The private key is stored in{' '}
            <code className="rounded bg-secondary px-1 py-0.5 font-mono">~/.config/umbra/keys/</code>{' '}
            and never exposed via the API. To rotate keys run{' '}
            <code className="rounded bg-secondary px-1 py-0.5 font-mono">umbra keys generate</code>.
          </p>
        </div>
      ) : null}
    </motion.div>
  );
}
