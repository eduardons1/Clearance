import type { Metadata } from "next";
import Link from "next/link";
import DemoSwitcher from "@/components/DemoSwitcher";
import "./globals.css";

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
    <html lang="en">
      <body>
        <nav className="nav">
          <Link href="/">Chat</Link>
          <Link href="/documents">Documents</Link>
          <DemoSwitcher />
        </nav>
        {children}
      </body>
    </html>
  );
}
