import type { Metadata } from "next";
import { Geist } from "next/font/google";
import AppShell from "@/components/layout/AppShell";
import "./globals.css";

const geist = Geist({
  subsets: ["latin"],
  variable: "--font-sans",
});

export const metadata: Metadata = {
  title: "Clearance",
  description: "Answers from your company documents, with cited sources",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={geist.variable}>
      <body>
        <div className="shell">
          <AppShell>{children}</AppShell>
        </div>
      </body>
    </html>
  );
}
