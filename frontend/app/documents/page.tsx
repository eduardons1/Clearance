"use client";

import { useCallback, useEffect, useState } from "react";
import UploadForm from "@/components/UploadForm";
import { api, type DemoUser, type Document } from "@/lib/api";
import styles from "./documents.module.css";

export default function DocumentsPage() {
  const [me, setMe] = useState<DemoUser | null>(null);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [error, setError] = useState<string | null>(null);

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

  async function remove(document: Document) {
    if (!window.confirm(`Delete "${document.title}"?`)) return;
    try {
      await api.deleteDocument(document.id);
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <main className={styles.page}>
      <h1>Documents</h1>
      {me && <UploadForm groups={me.groups} onUploaded={load} />}
      {error && <p className={styles.message}>{error}</p>}
      {documents.length === 0 ? (
        <p className={styles.hint}>No documents you can read yet.</p>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Title</th>
              <th>Groups</th>
              <th>Status</th>
              <th>Uploaded by</th>
              <th>Uploaded</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {documents.map((d) => (
              <tr key={d.id}>
                <td>{d.title}</td>
                <td>{d.groups.join(", ")}</td>
                <td>
                  <span className={styles[d.status]}>{d.status}</span>
                  {d.error && <div className={styles.reason}>{d.error}</div>}
                </td>
                <td>{d.uploaded_by}</td>
                <td>{new Date(d.created_at).toLocaleString()}</td>
                <td>
                  {d.uploaded_by === me?.id && (
                    <button type="button" onClick={() => remove(d)}>
                      Delete
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
