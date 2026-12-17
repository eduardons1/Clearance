"use client";

import { useRef, useState } from "react";
import styles from "@/app/documents/documents.module.css";
import { api } from "@/lib/api";

const ACCEPT = ".pdf,.docx,.pptx,.xlsx,.html,.md,.txt";

export default function UploadForm({
  groups,
  onUploaded,
}: {
  groups: string[];
  onUploaded: () => void;
}) {
  const form = useRef<HTMLFormElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  function toggle(group: string, checked: boolean) {
    setChosen((current) => (checked ? [...current, group] : current.filter((g) => g !== group)));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!file || chosen.length === 0) return;
    setBusy(true);
    setMessage(null);
    try {
      const document = await api.upload(file, chosen);
      if (document.duplicate) setMessage(`"${document.title}" was already uploaded.`);
      form.current?.reset();
      setFile(null);
      setChosen([]);
      onUploaded();
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form ref={form} className={styles.upload} onSubmit={submit}>
      <input
        type="file"
        accept={ACCEPT}
        onChange={(event) => setFile(event.target.files?.[0] ?? null)}
      />
      <fieldset className={styles.groups}>
        <legend>Who may read it</legend>
        {groups.map((group) => (
          <label key={group}>
            <input
              type="checkbox"
              checked={chosen.includes(group)}
              onChange={(event) => toggle(group, event.target.checked)}
            />
            {group}
          </label>
        ))}
      </fieldset>
      <button type="submit" disabled={!file || chosen.length === 0 || busy}>
        {busy ? "Uploading…" : "Upload"}
      </button>
      {file && chosen.length === 0 && <p className={styles.hint}>Choose at least one group.</p>}
      {message && <p className={styles.message}>{message}</p>}
    </form>
  );
}
