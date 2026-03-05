/**
 * Umbra — WhatsApp Baileys Bridge
 *
 * Runs as a Node.js subprocess. Communicates with the Python parent via
 * newline-delimited JSON-RPC on stdin/stdout.
 *
 *   Python → Bridge (stdin):    { "id": N, "method": "...", "params": {...} }
 *   Bridge → Python (stdout):   { "id": N, "result": ... }   (response)
 *                                { "id": -1, "event": "...", "data": ... }  (event)
 *
 * Supported methods:
 *   connect(credentials_dir)   → {}
 *   send(to, data)             → {}
 *   disconnect()               → {}
 *
 * Events emitted:
 *   ready                      → { qr?: string }
 *   message                    → { from, data, ts }
 *   disconnected               → {}
 */

import * as readline from "readline";
import * as path from "path";
import * as fs from "fs";
import makeWASocket, {
  DisconnectReason,
  useMultiFileAuthState,
  fetchLatestBaileysVersion,
  type WASocket,
  type BaileysEventMap,
} from "@whiskeysockets/baileys";
import pino from "pino";
import { type RpcRequest, type RpcResponse, type RpcEvent, type SendParams } from "./types";

// ── Globals ───────────────────────────────────────────────────────────────────

const logger = pino({ level: process.env.LOG_LEVEL ?? "warn" });

let sock: WASocket | null = null;

// Buffered incoming messages (drained by recv calls)
const incomingQueue: Array<{ from: string; data: string; ts: number }> = [];

// ── Stdio I/O ─────────────────────────────────────────────────────────────────

function emit(event: string, data?: unknown): void {
  const msg: RpcEvent = { id: -1, event, data };
  process.stdout.write(JSON.stringify(msg) + "\n");
}

function reply(id: number, result?: unknown, error?: string): void {
  const msg: RpcResponse = { id, ...(error ? { error } : { result: result ?? {} }) };
  process.stdout.write(JSON.stringify(msg) + "\n");
}

// ── Method handlers ───────────────────────────────────────────────────────────

async function handleConnect(
  id: number,
  params: Record<string, unknown>
): Promise<void> {
  const credDir = typeof params.credentials_dir === "string"
    ? params.credentials_dir
    : path.join(process.cwd(), "auth");

  fs.mkdirSync(credDir, { recursive: true });

  const { state, saveCreds } = await useMultiFileAuthState(credDir);
  const { version } = await fetchLatestBaileysVersion();

  sock = makeWASocket({
    version,
    auth: state,
    logger: logger as unknown as Parameters<typeof makeWASocket>[0]["logger"],
    printQRInTerminal: false,
    syncFullHistory: false,
  });

  sock.ev.on("creds.update", saveCreds);

  sock.ev.on("connection.update", (update: BaileysEventMap["connection.update"]) => {
    const { connection, qr, lastDisconnect } = update;

    if (qr) {
      emit("qr", { qr });
    }

    if (connection === "open") {
      emit("ready");
      reply(id, {});
    }

    if (connection === "close") {
      const code = (lastDisconnect?.error as { output?: { statusCode?: number } })
        ?.output?.statusCode;
      const shouldReconnect = code !== DisconnectReason.loggedOut;
      emit("disconnected", { code, shouldReconnect });
      // Don't auto-reconnect; let Python side decide
    }
  });

  sock.ev.on("messages.upsert", ({ messages, type }: BaileysEventMap["messages.upsert"]) => {
    if (type !== "notify") return;
    for (const msg of messages) {
      if (!msg.message || msg.key.fromMe) continue;
      const from = msg.key.remoteJid ?? "";
      // Read text payload — Umbra encodes binary as base65536 in text messages
      const body =
        msg.message.conversation ??
        msg.message.extendedTextMessage?.text ??
        null;
      if (!body) continue;
      incomingQueue.push({ from, data: body, ts: Date.now() });
      emit("message", { from, data: body, ts: Date.now() });
    }
  });
}

async function handleSend(id: number, params: Record<string, unknown>): Promise<void> {
  if (!sock) {
    reply(id, undefined, "not connected");
    return;
  }
  const { to, data } = params as SendParams;
  await sock.sendMessage(to, { text: data });
  reply(id, {});
}

async function handleDisconnect(id: number): Promise<void> {
  if (sock) {
    await sock.logout();
    sock = null;
  }
  reply(id, {});
  emit("disconnected");
}

// ── Main loop ─────────────────────────────────────────────────────────────────

async function main(): Promise<void> {
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });

  rl.on("line", (line: string) => {
    let req: RpcRequest;
    try {
      req = JSON.parse(line) as RpcRequest;
    } catch {
      return; // ignore malformed lines
    }

    const params = (req.params ?? {}) as Record<string, unknown>;

    switch (req.method) {
      case "connect":
        handleConnect(req.id, params).catch((err: Error) =>
          reply(req.id, undefined, String(err))
        );
        break;
      case "send":
        handleSend(req.id, params).catch((err: Error) =>
          reply(req.id, undefined, String(err))
        );
        break;
      case "disconnect":
        handleDisconnect(req.id).catch((err: Error) =>
          reply(req.id, undefined, String(err))
        );
        break;
      default:
        reply(req.id, undefined, `unknown method: ${req.method}`);
    }
  });

  rl.on("close", () => {
    // stdin closed — parent process exited; clean up
    if (sock) {
      sock.end(undefined);
    }
    process.exit(0);
  });

  // Signal readiness to be launched (Python waits for this line)
  emit("bridge_started");
}

main().catch((err: Error) => {
  process.stderr.write(`Bridge fatal error: ${err}\n`);
  process.exit(1);
});
