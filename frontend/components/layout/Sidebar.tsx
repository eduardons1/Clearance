"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import Icon from "@/components/Icon";
import SessionFooter from "@/components/layout/SessionFooter";
import { api } from "@/lib/api";
import styles from "./Sidebar.module.css";

const LINKS = [
  { href: "/", label: "Chat", icon: "chat", directorOnly: false },
  { href: "/documents", label: "Documents", icon: "document", directorOnly: false },
  { href: "/admin", label: "Admin", icon: "people", directorOnly: true },
] as const;

export default function Sidebar() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [director, setDirector] = useState(false);

  useEffect(() => {
    api.me().then(
      (me) => setDirector(me.role === "director"),
      () => setDirector(false),
    );
  }, []);

  return (
    <>
      <button
        type="button"
        className={`iconButton ${styles.menuButton}`}
        aria-label={open ? "Close menu" : "Open menu"}
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <Icon name={open ? "close" : "menu"} />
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
        <Link href="/" className={styles.wordmark} onClick={() => setOpen(false)}>
          Clearance
        </Link>
        <nav className={styles.nav}>
          {LINKS.filter((link) => director || !link.directorOnly).map(({ href, label, icon }) => (
            <Link
              key={href}
              href={href}
              className={`${styles.link} ${pathname === href ? styles.active : ""}`}
              aria-current={pathname === href ? "page" : undefined}
              onClick={() => setOpen(false)}
            >
              <Icon name={icon} />
              {label}
            </Link>
          ))}
        </nav>
        <div className={styles.footer}>
          <SessionFooter />
        </div>
      </aside>
    </>
  );
}
