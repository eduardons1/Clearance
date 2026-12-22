"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Icon from "@/components/Icon";
import { api, type User } from "@/lib/api";
import { initials } from "@/lib/roles";
import styles from "./SessionFooter.module.css";

export default function SessionFooter() {
  const [me, setMe] = useState<User | null>(null);
  const router = useRouter();

  useEffect(() => {
    api.me().then(setMe, () => setMe(null));
  }, []);

  async function signOut() {
    await api.logout().catch(() => undefined);
    router.push("/login");
  }

  if (!me) return null;

  return (
    <div className={styles.wrap}>
      <span className={styles.avatar}>{initials(me.name)}</span>
      <span className={styles.meta}>
        <span className={styles.name}>{me.name}</span>
        <span className={styles.caption}>{me.role === "director" ? "Director" : "Signed in"}</span>
      </span>
      <button
        type="button"
        className="iconButton"
        aria-label="Sign out"
        title="Sign out"
        onClick={signOut}
      >
        <Icon name="signOut" />
      </button>
    </div>
  );
}
