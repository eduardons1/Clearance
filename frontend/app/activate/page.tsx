"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import styles from "../auth.module.css";

export default function ActivatePage() {
  const [mode, setMode] = useState<"setup" | "invite">("setup");
  const [code, setCode] = useState("");
  const [key, setKey] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "setup") await api.activateSetup(code, username, password);
      else await api.activateInvite(username, key, password);
      router.push("/");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className={styles.page}>
      <div className={styles.card}>
        <h1>Activate account</h1>
        <p className={styles.lead}>
          The first director uses the setup code. Everyone else uses the invite key.
        </p>
        <form className={styles.form} onSubmit={submit}>
          <label>
            Account type
            <select
              value={mode}
              onChange={(event) => setMode(event.target.value as "setup" | "invite")}
            >
              <option value="setup">First director</option>
              <option value="invite">Invited account</option>
            </select>
          </label>
          {mode === "setup" ? (
            <label>
              Setup code
              <input value={code} onChange={(event) => setCode(event.target.value)} required />
            </label>
          ) : (
            <label>
              Invite key
              <input value={key} onChange={(event) => setKey(event.target.value)} required />
            </label>
          )}
          <label>
            Username
            <input
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              required
            />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="new-password"
              required
            />
          </label>
          {error && <p className={styles.error}>{error}</p>}
          <div className={styles.actions}>
            <button type="submit" className={styles.primary} disabled={busy}>
              {busy ? "Activating…" : "Activate"}
            </button>
          </div>
        </form>
        <p className={styles.switch}>
          Already have an account? <a href="/login">Sign in</a>
        </p>
      </div>
    </main>
  );
}
