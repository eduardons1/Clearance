"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { api, DEMO_USER_KEY, demoUser, type DemoUser } from "@/lib/api";
import { initials, roleLabel } from "@/lib/roles";
import styles from "./DemoSwitcher.module.css";

const noSubscription = () => () => {};

// shortcut(M2): a picker stands in for sign-in; M2 replaces it with OIDC
export default function DemoSwitcher() {
  const [users, setUsers] = useState<DemoUser[]>([]);
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  // localStorage exists only in the browser: the server renders "", the browser the choice.
  // No subscription: the choice changes only through switchTo, which reloads the page.
  const current = useSyncExternalStore(noSubscription, demoUser, () => "");
  const selected = users.find((user) => user.id === current);
  const label = selected ? roleLabel(selected.id, selected.name) : "User";

  useEffect(() => {
    api.demoUsers().then(setUsers, () => setUsers([]));
  }, []);

  useEffect(() => {
    if (!open) return;
    function onPointer(event: MouseEvent) {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function switchTo(id: string) {
    localStorage.setItem(DEMO_USER_KEY, id);
    // a reload drops the open conversation and every list fetched as the previous user
    window.location.reload();
  }

  return (
    <div className={styles.wrap} ref={wrap}>
      <button
        type="button"
        className={styles.trigger}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Signed in as"
        onClick={() => setOpen((value) => !value)}
      >
        <span className={styles.avatar}>{initials(label)}</span>
        <span className={styles.meta}>
          <span className={styles.name}>{label}</span>
          <span className={styles.caption}>Signed in as</span>
        </span>
      </button>
      {open && (
        <div className={styles.menu} role="menu" aria-label="Switch user">
          <p className={styles.menuTitle}>Switch demo user</p>
          {users.map((user) => {
            const name = roleLabel(user.id, user.name);
            return (
              <button
                key={user.id}
                type="button"
                role="menuitemradio"
                aria-checked={user.id === current}
                className={styles.option}
                onClick={() => switchTo(user.id)}
              >
                <span className={styles.avatar}>{initials(name)}</span>
                <span>
                  <span className={styles.optionName}>{name}</span>
                  <span className={styles.optionGroups}>{user.groups.join(", ")}</span>
                </span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
