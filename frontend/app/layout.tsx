import './globals.css';
import type { Metadata } from 'next';
import { SocketProvider } from '@/lib/useSocket';

export const metadata: Metadata = {
  title: 'Fraud Detection — Live Dashboard',
  description: 'Real-time fraud decision monitoring',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <SocketProvider>{children}</SocketProvider>
      </body>
    </html>
  );
}
