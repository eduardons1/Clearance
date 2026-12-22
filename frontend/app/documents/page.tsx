"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Icon from "@/components/Icon";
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

function sentLabel(iso: string, mine: boolean): string {
  const date = new Date(iso);
  const now = new Date();
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startThat = new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  const days = Math.round((startToday - startThat) / 86_400_000);
  const time = date.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });
  // the API names other uploaders only by id, which says nothing to a reader
  const who = mine ? " by you" : "";
  if (days === 0) return `Today, ${time}${who}`;
  if (days === 1) return `Yesterday, ${time}${who}`;
  return `${date.toLocaleDateString("en-US")}, ${time}${who}`;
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
            <button type="button" className="button primary" onClick={() => setUploadOpen(true)}>
              <Icon name="upload" />
              Upload document
            </button>
          )}
        </header>

        <div className={styles.filters}>
          <div className={styles.search}>
            <Icon name="search" />
            <input
              className="input"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search title"
              aria-label="Search title"
            />
          </div>
          <select
            className="input"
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

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {notice && (
          <p className={styles.muted} role="status">
            {notice}
          </p>
        )}

        {visible.length === 0 ? (
          <p className={styles.muted}>
            {documents.length === 0 ? "No documents you can read yet." : "No documents found."}
          </p>
        ) : (
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Who can read</th>
                  <th>Status</th>
                  <th>Uploaded</th>
                  <th aria-label="Actions" />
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
                          {document.error && (
                            <span className={styles.reason}>{document.error}</span>
                          )}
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
                      {sentLabel(document.created_at, document.uploaded_by === me?.id)}
                    </td>
                    <td>
                      {document.uploaded_by === me?.id && (
                        <button
                          type="button"
                          className="iconButton"
                          aria-label={`Delete ${document.title}`}
                          onClick={() => remove(document)}
                        >
                          <Icon name="trash" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <p className={styles.muted}>No file leaves this computer.</p>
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
