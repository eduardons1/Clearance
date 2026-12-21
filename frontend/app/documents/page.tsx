"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import UploadForm from "@/components/documents/UploadForm";
import { api, type Document, type User } from "@/lib/api";
import { groupLabel, groupsLabel, sortGroups } from "@/lib/groups";
import styles from "./documents.module.css";

const STATUS: Record<string, string> = {
  processing: "Processing",
  ready: "Ready",
  failed: "Failed",
};

function fileKind(mime: string): string {
  if (mime === "application/pdf") return "PDF";
  if (mime.includes("spreadsheet")) return "XLSX";
  if (mime.includes("wordprocessing")) return "DOCX";
  if (mime.includes("presentation")) return "PPTX";
  if (mime === "text/html") return "HTML";
  if (mime === "text/markdown") return "MD";
  return "TXT";
}

function sentLabel(iso: string, uploadedBy: string): string {
  const date = new Date(iso);
  const now = new Date();
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startThat = new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  const days = Math.round((startToday - startThat) / 86_400_000);
  const time = date.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });
  const who = uploadedBy;
  if (days === 0) return `Today, ${time} by ${who}`;
  if (days === 1) return `Yesterday, ${time} by ${who}`;
  return `${date.toLocaleDateString("en-US")}, ${time} by ${who}`;
}

export default function DocumentsPage() {
  const [me, setMe] = useState<User | null>(null);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);

  const load = useCallback(() => {
    api
      .documents()
      .then((list) => {
        setDocuments(list);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    api.me().then(setMe, (e: Error) => setError(e.message));
    load();
  }, [load]);

  // ingestion runs in the background, so poll while anything is still processing
  const processing = documents.some((d) => d.status === "processing");
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [processing, load]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return documents.filter((document) => {
      const titleOk = document.title.toLowerCase().includes(needle);
      const groupOk = group === "" || document.groups.includes(group);
      return titleOk && groupOk;
    });
  }, [documents, query, group]);

  async function remove(document: Document) {
    if (!window.confirm(`Delete "${document.title}"?`)) return;
    try {
      await api.deleteDocument(document.id);
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const count = documents.length;
  const countLabel = count === 1 ? "1 document" : `${count} documents`;

  return (
    <main className={styles.page}>
      <div className={styles.inner}>
        <header className={styles.header}>
          <div>
            <h1>Documents</h1>
            <p className={styles.count}>{countLabel}</p>
          </div>
          {me?.may_upload && (
            <button type="button" className={styles.send} onClick={() => setUploadOpen(true)}>
              <span aria-hidden="true">↑</span>
              Upload document
            </button>
          )}
        </header>

        <div className={styles.filters}>
          <label className={styles.search}>
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="11" cy="11" r="6.25" stroke="currentColor" strokeWidth="1.6" />
              <path d="M16 16.5 20 20.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search title"
              aria-label="Search title"
            />
          </label>
          <select
            value={group}
            onChange={(event) => setGroup(event.target.value)}
            aria-label="Filter by group"
          >
            <option value="">All groups</option>
            {sortGroups(me?.groups ?? []).map((item) => (
              <option key={item} value={item}>
                {groupLabel(item)}
              </option>
            ))}
          </select>
        </div>

        {error && <p className={styles.message}>{error}</p>}
        {notice && <p className={styles.notice}>{notice}</p>}

        {visible.length === 0 ? (
          <p className={styles.empty}>
            {documents.length === 0
              ? "No documents you can read yet."
              : "No documents found."}
          </p>
        ) : (
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Title</th>
                <th>Who can read</th>
                <th>Status</th>
                <th>Uploaded</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {visible.map((document) => (
                <tr key={document.id}>
                  <td>
                    <span className={styles.titleCell}>
                      <span className={styles.kind}>{fileKind(document.mime_type)}</span>
                      <span>
                        {document.title}
                        {document.error && <span className={styles.reason}>{document.error}</span>}
                      </span>
                    </span>
                  </td>
                  <td>{groupsLabel(document.groups)}</td>
                  <td>
                    <span className={`${styles.status} ${styles[document.status] ?? ""}`}>
                      <span className={styles.dot} />
                      {STATUS[document.status] ?? document.status}
                    </span>
                  </td>
                  <td className={styles.sent}>
                    {sentLabel(
                      document.created_at,
                      document.uploaded_by === me?.id ? me.name : document.uploaded_by,
                    )}
                  </td>
                  <td>
                    <span className={styles.rowActions}>
                      <span className={styles.iconButton} title={groupsLabel(document.groups)}>
                        <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                          <rect x="6" y="11" width="12" height="9" rx="1.5" stroke="currentColor" strokeWidth="1.6" />
                          <path d="M8.5 11V8.5a3.5 3.5 0 0 1 7 0V11" stroke="currentColor" strokeWidth="1.6" />
                        </svg>
                      </span>
                      {document.uploaded_by === me?.id && (
                        <button
                          type="button"
                          className={styles.iconButton}
                          aria-label={`Delete ${document.title}`}
                          onClick={() => remove(document)}
                        >
                          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                            <path d="M5 7h14M10 7V5h4v2M8 7l.8 12h6.4L16 7" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                          </svg>
                        </button>
                      )}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <p className={styles.footer}>No file leaves this computer.</p>
      </div>

      {uploadOpen && me && (
        <UploadForm
          groups={me.groups}
          onClose={() => setUploadOpen(false)}
          onUploaded={(note) => {
            setUploadOpen(false);
            setNotice(note ?? null);
            load();
          }}
        />
      )}
    </main>
  );
}
