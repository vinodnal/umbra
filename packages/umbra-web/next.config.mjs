/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: 'standalone',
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
