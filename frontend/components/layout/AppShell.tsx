"use client";

import { usePathname } from "next/navigation";
import Sidebar from "@/components/layout/Sidebar";

const BARE = new Set(["/login", "/activate"]);

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  if (BARE.has(pathname)) {
    return <div className="main">{children}</div>;
  }
  return (
    <>
      <Sidebar />
      <div className="main">{children}</div>
    </>
  );
}
