import './globals.css';
import { ReactNode } from 'react';

export const metadata = {
  title: 'Bioinformatics Platform',
  description: 'Scientific data portal',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}