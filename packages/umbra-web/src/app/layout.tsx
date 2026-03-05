import type { Metadata } from 'next';
import './globals.css';
import { Sidebar } from '@/components/sidebar';

export const metadata: Metadata = {
  title: 'Umbra Dashboard',
  description: 'Umbra tunneling system management dashboard',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased min-h-screen flex bg-[#0e1117]">
        <Sidebar />
        <main className="flex-1 ml-64 min-h-screen overflow-y-auto">
          <div className="p-8 max-w-6xl mx-auto">{children}</div>
        </main>
      </body>
    </html>
  );
}
