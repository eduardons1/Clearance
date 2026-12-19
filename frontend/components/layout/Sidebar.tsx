"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import DemoSwitcher from "@/components/layout/DemoSwitcher";
import styles from "./Sidebar.module.css";

function ChatIcon() {
  return (
    <svg className={styles.icon} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M5 6.5A2.5 2.5 0 0 1 7.5 4h9A2.5 2.5 0 0 1 19 6.5v7A2.5 2.5 0 0 1 16.5 16H10l-4 3.5V16H7.5A2.5 2.5 0 0 1 5 13.5v-7Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function DocsIcon() {
  return (
    <svg className={styles.icon} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M7 4.75h7.5L19 9.25V19.25A1.75 1.75 0 0 1 17.25 21H7A1.75 1.75 0 0 1 5.25 19.25V6.5A1.75 1.75 0 0 1 7 4.75Z"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <path d="M14.5 4.75V9.25H19" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  );
}

export default function Sidebar() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        type="button"
        className={styles.menuButton}
        aria-label={open ? "Close menu" : "Open menu"}
        onClick={() => setOpen((value) => !value)}
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M5 7h14M5 12h14M5 17h14" stroke="currentColor" strokeWidth="1.8" />
        </svg>
      </button>
      {open && (
        <button
          type="button"
          className={styles.backdrop}
          aria-label="Close menu"
          onClick={() => setOpen(false)}
        />
      )}
      <aside className={`${styles.sidebar} ${open ? styles.open : ""}`}>
        <div className={styles.brand}>
          <Link href="/" className={styles.wordmark} onClick={() => setOpen(false)}>
            Clearance
          </Link>
          <span className={styles.badge}>Demo</span>
        </div>
        <nav className={styles.nav}>
          <Link
            href="/"
            className={`${styles.link} ${pathname === "/" ? styles.active : ""}`}
            onClick={() => setOpen(false)}
          >
            <ChatIcon />
            Chat
          </Link>
          <Link
            href="/documents"
            className={`${styles.link} ${pathname.startsWith("/documents") ? styles.active : ""}`}
            onClick={() => setOpen(false)}
          >
            <DocsIcon />
            Documents
          </Link>
        </nav>
        <div className={styles.footer}>
          <DemoSwitcher />
        </div>
      </aside>
    </>
  );
}
