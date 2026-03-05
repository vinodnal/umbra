/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: 'standalone',
  async rewrites() {
    return [
      {
        source: '/api/umbra/:path*',
        destination: `${process.env.NEXT_PUBLIC_UMBRA_API_URL || 'http://localhost:8081'}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
