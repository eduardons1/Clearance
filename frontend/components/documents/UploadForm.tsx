"use client";

import { useEffect, useRef, useState } from "react";
import Icon from "@/components/Icon";
import styles from "./UploadForm.module.css";
import { api } from "@/lib/api";
import { groupLabel, sortGroups } from "@/lib/groups";

const ACCEPT = ".pdf,.docx,.pptx,.xlsx,.html,.md,.txt";
const MAX_BYTES = 50 * 1024 * 1024;

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function UploadForm({
  groups,
  onUploaded,
  onClose,
}: {
  groups: string[];
  onUploaded: (note?: string) => void;
  onClose: () => void;
}) {
  const form = useRef<HTMLFormElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const ordered = sortGroups(groups);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape" && !busy) onClose();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [busy, onClose]);

  function take(next: File | null) {
    setMessage(null);
    if (next && next.size > MAX_BYTES) {
      setFile(null);
      setMessage("The file is larger than 50 MB.");
      return;
    }
    setFile(next);
  }

  function toggle(group: string, checked: boolean) {
    setChosen((current) => (checked ? [...current, group] : current.filter((g) => g !== group)));
  }

  function clear() {
    form.current?.reset();
    setFile(null);
    setChosen([]);
    setMessage(null);
    if (input.current) input.current.value = "";
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!file || chosen.length === 0 || busy) return;
    setBusy(true);
    setMessage(null);
    try {
      const document = await api.upload(file, chosen);
      onUploaded(document.duplicate ? `"${document.title}" was already uploaded.` : undefined);
    } catch (error) {
      setMessage((error as Error).message);
      setBusy(false);
    }
  }

  return (
    <div
      className={styles.backdrop}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <form
        ref={form}
        className={styles.dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby="upload-title"
        onSubmit={submit}
      >
        <h2 id="upload-title">Upload document</h2>
        <label
          className={`${styles.drop} ${dragging ? styles.dropActive : ""}`}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            take(event.dataTransfer.files?.[0] ?? null);
          }}
        >
          <input
            ref={input}
            type="file"
            accept={ACCEPT}
            className={styles.fileInput}
            onChange={(event) => take(event.target.files?.[0] ?? null)}
          />
          <Icon name="upload" />
          <span className={styles.dropTitle}>Drag a file or choose one from your computer</span>
          <span className={styles.dropHint}>
            PDF, DOCX, PPTX, XLSX, HTML, Markdown, or TXT, up to 50 MB
          </span>
        </label>

        {file && (
          <div className={styles.fileCard}>
            <span className={styles.fileMeta}>
              <span className={styles.fileName}>{file.name}</span>
              <span className={styles.fileSize}>{formatSize(file.size)}</span>
            </span>
            <button
              type="button"
              className="iconButton"
              aria-label="Remove file"
              disabled={busy}
              onClick={clear}
            >
              <Icon name="close" />
            </button>
          </div>
        )}

        <fieldset className={styles.groups}>
          <legend>Who can read</legend>
          <div className={styles.groupGrid}>
            {ordered.map((group) => (
              <label
                key={group}
                className={`check ${group === "all-employees" ? styles.groupWide : ""}`}
              >
                <input
                  type="checkbox"
                  checked={chosen.includes(group)}
                  onChange={(event) => toggle(group, event.target.checked)}
                />
                {groupLabel(group)}
              </label>
            ))}
          </div>
        </fieldset>
        {chosen.length === 0 && <p className={styles.hint}>Choose at least one group.</p>}
        {message && (
          <p className="error" role="alert">
            {message}
          </p>
        )}

        <div className={styles.actions}>
          <button type="button" className="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button
            type="submit"
            className="button primary"
            disabled={!file || chosen.length === 0 || busy}
          >
            {busy ? "Uploading…" : "Send"}
          </button>
        </div>
      </form>
    </div>
  );
}
