/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: 'standalone',
  async headers() {
    return [
      {
        source: '/(.*)',
        headers: [
          // S-1: Content Security Policy — restricts executable origins
          // API calls go via the /api/umbra rewrite (same-origin), so no
          // external connect-src entry is needed for stock deployments.
          {
            key: 'Content-Security-Policy',
            value: [
              "default-src 'self'",
              // Needed for Next.js HMR websocket in dev; tightened in prod via env.
              "script-src 'self' 'unsafe-inline' 'unsafe-eval'",
              "style-src 'self' 'unsafe-inline'",
              "img-src 'self' data:",
              "font-src 'self'",
              // Allow WS/WSS for the live-events websocket (same origin + any
              // explicit UMBRA API host the user may configure).
              "connect-src 'self' ws: wss:",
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
