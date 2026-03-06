import type { Metadata } from 'next';
import './globals.css';
import { DashboardShell } from '@/components/dashboard-shell';
import { ThemeProvider } from '@/components/ThemeProvider';
import { RoleProvider } from '@/lib/role-context';
import { Toaster } from 'sonner';

export const metadata: Metadata = {
  title: { default: 'Umbra Dashboard', template: '%s · Umbra' },
  description: 'Umbra tunneling system management dashboard',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body className="min-h-screen bg-background antialiased">
        <ThemeProvider attribute="class" defaultTheme="dark" enableSystem={false}>
          <RoleProvider>
            <DashboardShell>{children}</DashboardShell>
          </RoleProvider>
          <Toaster
            theme="dark"
            position="bottom-right"
            toastOptions={{
              style: {
                background: 'hsl(222 47% 10%)',
                border: '1px solid hsl(215 28% 17%)',
                color: 'hsl(213 31% 91%)',
              },
            }}
          />
        </ThemeProvider>
      </body>
    </html>
  );
}
