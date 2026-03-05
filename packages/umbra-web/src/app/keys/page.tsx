'use client';

import { useEffect, useState } from 'react';
import { Copy, Check, KeyRound, ShieldCheck, Fingerprint } from 'lucide-react';
import { api, type PublicKeyInfo } from '@/lib/api';

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <button
      onClick={copy}
      className="p-1.5 rounded-md hover:bg-white/10 text-slate-500 hover:text-slate-300 transition-colors"
      title="Copy"
    >
      {copied ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}
    </button>
  );
}

export default function KeysPage() {
  const [keyInfo, setKeyInfo] = useState<PublicKeyInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api.publicKey()
      .then(setKeyInfo)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load key'))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">Keys</h1>
        <p className="mt-0.5 text-sm text-slate-500">Node identity and cryptographic keys</p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/20 bg-red-500/5 p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-slate-500">
          <KeyRound className="h-4 w-4 animate-pulse" /> Loading…
        </div>
      ) : keyInfo ? (
        <div className="space-y-4">
          {/* Public Key */}
          <div className="card p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-300">
              <KeyRound className="h-4 w-4 text-umbra-400" /> Public Key (Noise IK / X25519)
            </div>
            <div className="flex items-start gap-2 rounded-lg bg-black/40 px-3 py-2.5">
              <code className="flex-1 break-all font-mono text-xs text-slate-300">
                {keyInfo.public_key}
              </code>
              <CopyButton text={keyInfo.public_key} />
            </div>
            <p className="text-xs text-slate-600">
              Share this key with trusted clients. It acts as the server identity for Noise IK
              mutual authentication.
            </p>
          </div>

          {/* Fingerprint */}
          {keyInfo.fingerprint && (
            <div className="card p-5 space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-300">
                <Fingerprint className="h-4 w-4 text-umbra-400" /> Fingerprint (BLAKE2s/256)
              </div>
              <div className="flex items-center gap-2 rounded-lg bg-black/40 px-3 py-2.5">
                <code className="flex-1 font-mono text-xs text-slate-300">
                  {keyInfo.fingerprint}
                </code>
                <CopyButton text={keyInfo.fingerprint} />
              </div>
              <p className="text-xs text-slate-600">
                Use this shorter fingerprint for out-of-band verification.
              </p>
            </div>
          )}

          {/* Security info */}
          <div className="card p-5 space-y-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-300">
              <ShieldCheck className="h-4 w-4 text-umbra-400" /> Protocol
            </div>
            <dl className="grid grid-cols-2 gap-x-6 gap-y-1.5 text-xs">
              <dt className="text-slate-500">Handshake</dt>
              <dd className="text-slate-300 font-mono">Noise_IK_25519_ChaChaPoly_BLAKE2s</dd>
              <dt className="text-slate-500">DH</dt>
              <dd className="text-slate-300 font-mono">Curve25519</dd>
              <dt className="text-slate-500">Encryption</dt>
              <dd className="text-slate-300 font-mono">ChaCha20-Poly1305</dd>
              <dt className="text-slate-500">Hash</dt>
              <dd className="text-slate-300 font-mono">BLAKE2s</dd>
            </dl>
          </div>

          <p className="text-xs text-slate-600">
            The private key is stored in <code className="font-mono">~/.config/umbra/keys/</code> and
            never exposed via the API. To rotate keys use <code className="font-mono">umbra keys generate</code>.
          </p>
        </div>
      ) : null}
    </div>
  );
}
