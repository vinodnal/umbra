/** RPC request from Python */
export interface RpcRequest {
  id: number;
  method: string;
  params?: Record<string, unknown>;
}

/** RPC response back to Python */
export interface RpcResponse {
  id: number;
  result?: unknown;
  error?: string;
}

/** Asynchronous event emitted to Python (id == -1) */
export interface RpcEvent {
  id: -1;
  event: string;
  data?: unknown;
}

/** A pending outbound chunk: data to send to a remote recipient */
export interface SendParams {
  to: string;          // WhatsApp JID (e.g. "1234567890@s.whatsapp.net")
  data: string;        // base65536-encoded payload bytes
}

/** Received message chunk from WhatsApp */
export interface ReceivedMessage {
  from: string;
  data: string;       // base65536-encoded payload bytes
  ts: number;         // unix timestamp ms
}
