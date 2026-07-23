const rawWs = process.env.NEXT_PUBLIC_ORCHESTRATOR_WS || 'ws://localhost:3000';
const rawHttp = process.env.NEXT_PUBLIC_ORCHESTRATOR_HTTP || 'http://localhost:3000';

// socket.io handshakes over HTTP(S) before upgrading, so normalize ws(s):// -> http(s)://.
export const ORCHESTRATOR_SOCKET_URL = rawWs
  .replace(/^ws:\/\//, 'http://')
  .replace(/^wss:\/\//, 'https://');

export const ORCHESTRATOR_HTTP_URL = rawHttp.replace(/\/$/, '');

export const FLAG_WINDOW_MINUTES = 5;
export const TPS_WINDOW_SECONDS = 10;
export const MAX_FEED_ROWS = 200;
export const RINGS_POLL_MS = 15000;
