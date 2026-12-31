export type RealtimeState = "idle" | "connecting" | "open" | "closed";

export interface RealtimeMessage {
  type: string;
  [key: string]: unknown;
}

export interface SocketLike {
  send(data: string): void;
  close(code?: number, reason?: string): void;
  onopen: ((event: unknown) => void) | null;
  onclose: ((event: unknown) => void) | null;
  onerror: ((event: unknown) => void) | null;
  onmessage: ((event: { data: unknown }) => void) | null;
}

export interface RealtimeOptions {
  url: () => string;
  onEvent?: (message: RealtimeMessage) => void;
  onStateChange?: (state: RealtimeState) => void;
  createSocket?: (url: string) => SocketLike;
  minBackoffMs?: number;
  maxBackoffMs?: number;
  ackTimeoutMs?: number;
  setTimeoutFn?: (fn: () => void, ms: number) => unknown;
  clearTimeoutFn?: (handle: unknown) => void;
  randomFn?: () => number;
}

interface PendingMessage {
  message: RealtimeMessage;
  ackId?: string;
  attempts: number;
}

const DEFAULT_MIN_BACKOFF = 1_000;
const DEFAULT_MAX_BACKOFF = 30_000;
const DEFAULT_ACK_TIMEOUT = 8_000;
const MAX_ATTEMPTS = 5;

export class RealtimeClient {
  private socket: SocketLike | null = null;
  private state: RealtimeState = "idle";
  private queue: PendingMessage[] = [];
  private waitingAck = new Map<string, PendingMessage>();
  private retries = 0;
  private reconnectHandle: unknown = null;
  private ackHandles = new Map<string, unknown>();
  private closedByUs = false;

  constructor(private readonly options: RealtimeOptions) {}

  getState(): RealtimeState {
    return this.state;
  }

  pendingCount(): number {
    return this.queue.length + this.waitingAck.size;
  }

  connect(): void {
    if (this.state === "connecting" || this.state === "open") return;
    this.closedByUs = false;
    this.setState("connecting");

    const create = this.options.createSocket ?? ((url: string) => new WebSocket(url) as SocketLike);
    let socket: SocketLike;
    try {
      socket = create(this.options.url());
    } catch {
      this.setState("closed");
      this.scheduleReconnect();
      return;
    }
    this.socket = socket;

    socket.onopen = () => {
      if (this.socket !== socket) return;
      this.retries = 0;
      this.setState("open");
      this.flush();
    };
    socket.onmessage = (event) => {
      if (this.socket === socket) this.handleMessage(event.data);
    };
    socket.onerror = () => {
    };
    socket.onclose = () => {
      if (this.socket !== socket) return;
      this.socket = null;
      this.setState("closed");
      if (!this.closedByUs) this.scheduleReconnect();
    };
  }

  send(message: RealtimeMessage, ackId?: string): void {
    const pending: PendingMessage = { message, ackId, attempts: 0 };
    if (this.state !== "open" || this.socket === null) {
      this.queue.push(pending);
      return;
    }
    this.write(pending);
  }

  close(): void {
    this.closedByUs = true;
    this.cancelReconnect();
    for (const handle of this.ackHandles.values()) this.clearTimer(handle);
    this.ackHandles.clear();
    this.socket?.close(1000, "client closed");
    this.socket = null;
    this.setState("closed");
  }

  private setState(state: RealtimeState): void {
    if (this.state === state) return;
    this.state = state;
    this.options.onStateChange?.(state);
  }

  private write(pending: PendingMessage): void {
    pending.attempts += 1;
    try {
      this.socket?.send(JSON.stringify(pending.message));
    } catch {
      this.queue.push(pending);
      return;
    }
    if (pending.ackId) {
      this.waitingAck.set(pending.ackId, pending);
      this.armAckTimer(pending.ackId);
    }
  }

  private armAckTimer(ackId: string): void {
    const handle = this.setTimer(() => {
      const pending = this.waitingAck.get(ackId);
      this.ackHandles.delete(ackId);
      if (!pending) return;
      this.waitingAck.delete(ackId);
      if (pending.attempts >= MAX_ATTEMPTS) return;
      this.queue.push(pending);
      if (this.state === "open") this.flush();
    }, this.options.ackTimeoutMs ?? DEFAULT_ACK_TIMEOUT);
    this.ackHandles.set(ackId, handle);
  }

  private flush(): void {
    const cho = this.queue;
    this.queue = [];
    for (const pending of cho) this.write(pending);
  }

  private handleMessage(raw: unknown): void {
    let message: RealtimeMessage;
    try {
      message = JSON.parse(String(raw)) as RealtimeMessage;
    } catch {
      return;
    }
    const ackId = typeof message.ack_id === "string" ? message.ack_id : undefined;
    if (ackId) {
      this.waitingAck.delete(ackId);
      const handle = this.ackHandles.get(ackId);
      if (handle !== undefined) {
        this.clearTimer(handle);
        this.ackHandles.delete(ackId);
      }
    }
    if (message.type === "auth.expired") {
      this.retries = 0;
    }
    this.options.onEvent?.(message);
  }

  private scheduleReconnect(): void {
    this.cancelReconnect();
    const min = this.options.minBackoffMs ?? DEFAULT_MIN_BACKOFF;
    const max = this.options.maxBackoffMs ?? DEFAULT_MAX_BACKOFF;
    const co_ban = Math.min(max, min * 2 ** this.retries);
    const rand = this.options.randomFn ?? Math.random;
    const cho = Math.round(co_ban * (0.5 + rand() * 0.5));
    this.retries += 1;
    this.reconnectHandle = this.setTimer(() => {
      this.reconnectHandle = null;
      this.connect();
    }, cho);
  }

  private cancelReconnect(): void {
    if (this.reconnectHandle !== null) {
      this.clearTimer(this.reconnectHandle);
      this.reconnectHandle = null;
    }
  }

  private setTimer(fn: () => void, ms: number): unknown {
    return (this.options.setTimeoutFn ?? setTimeout)(fn, ms);
  }

  private clearTimer(handle: unknown): void {
    (this.options.clearTimeoutFn ?? clearTimeout)(handle as never);
  }
}
