/** @type {import('next').NextConfig} */
const isDev = process.env.NODE_ENV !== 'production';

// Build the extra connect-src origins:
//  • In dev: allow any localhost/127.0.0.1 port so the endpoint switcher
//    (which sets localStorage('umbra_api_url') = 'http://localhost:8081')
//    and the direct WebSocket fallback both work without CSP violations.
//  • In prod: allow the explicitly configured API host (if any) so the
//    endpoint switcher still works when NEXT_PUBLIC_UMBRA_API_URL is an
//    off-origin URL (e.g. https://api.example.com).
const extraConnectSrc = (() => {
  if (isDev) return 'http://localhost:* http://127.0.0.1:* ws://localhost:* ws://127.0.0.1:*';
  const apiUrl = process.env.NEXT_PUBLIC_UMBRA_API_URL;
  if (apiUrl) {
    try {
      const { origin } = new URL(apiUrl);
      const wsOrigin = origin.replace(/^https?/, (p) => (p === 'https' ? 'wss:' : 'ws:'));
      return `${origin} ${wsOrigin}`;
    } catch { /* ignore */ }
  }
  return '';
})();

const nextConfig = {
  reactStrictMode: true,
  output: 'standalone',
  async headers() {
    return [
      {
        source: '/(.*)',
        headers: [
          {
            key: 'Content-Security-Policy',
            value: [
              "default-src 'self'",
              // Needed for Next.js HMR websocket in dev; tightened in prod via env.
              "script-src 'self' 'unsafe-inline' 'unsafe-eval'",
              "style-src 'self' 'unsafe-inline'",
              "img-src 'self' data:",
              "font-src 'self'",
              // 'self' covers proxied API calls (/api/umbra rewrite).
              // ws:/wss: covers the live-events WebSocket (same-origin in prod).
              // extraConnectSrc adds localhost in dev, or the explicit API host in prod.
              `connect-src 'self' ws: wss:${extraConnectSrc ? ' ' + extraConnectSrc : ''}`,
              "frame-ancestors 'none'",
              "base-uri 'self'",
              "form-action 'self'",
            ].join('; '),
          },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          {
            key: 'Permissions-Policy',
            value: 'camera=(), microphone=(), geolocation=()',
          },
        ],
      },
    ];
  },
  async rewrites() {
    // API_URL is consumed server-side (Node.js) so it's safe to use the internal
    // docker hostname (e.g. http://server:8081).  The browser never sees this URL.
    // For WebSocket (/ws/events), Next.js rewrites don't proxy WS traffic.
    // The client-side code computes the WS URL directly from either:
    //   - localStorage('umbra_api_url')  [endpoint switcher override]
    //   - NEXT_PUBLIC_UMBRA_WS_URL       [explicit WS URL for prod deployments]
    //   - NEXT_PUBLIC_UMBRA_API_URL      [derived from API URL]
    const apiUrl = process.env.NEXT_PUBLIC_UMBRA_API_URL || 'http://localhost:8081';
    return [
      {
        source: '/api/umbra/:path*',
        destination: `${apiUrl}/api/:path*`,
      },
      {
        source: '/umbra/health',
        destination: `${apiUrl}/health`,
      },
    ];
  },
};

export default nextConfig;
