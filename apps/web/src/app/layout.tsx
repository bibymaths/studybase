import './globals.css';
import { ReactNode } from 'react';
import Providers from './providers';
import Navbar from '@/components/layout/Navbar';

export const metadata = {
  title: 'ChronosPTM',
  description: 'High-performance bioinformatics platform for time-series and multi-omics data',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen bg-white dark:bg-gray-950 text-gray-800 dark:text-gray-100 transition-colors">
        <Providers>
          <Navbar />
          {children}
        </Providers>
      </body>
    </html>
  );
}