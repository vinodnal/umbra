import type { Metadata } from 'next';
import './globals.css';
import { DashboardShell } from '@/components/dashboard-shell';

export const metadata: Metadata = {
  title: 'Umbra Dashboard',
  description: 'Umbra tunneling system management dashboard',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="flex min-h-screen bg-[#0e1117] antialiased">
        <DashboardShell>{children}</DashboardShell>
      </body>
    </html>
  );
}
