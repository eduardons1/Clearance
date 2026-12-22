"use client";

import { useEffect, useState } from "react";
import Icon from "@/components/Icon";
import { api, type Citation, type Passage } from "@/lib/api";
import styles from "./SourcesPanel.module.css";

export default function SourcesPanel({
  citation,
  onClose,
}: {
  citation: Citation;
  onClose: () => void;
}) {
  const [passage, setPassage] = useState<Passage | null>(null);
  // a 404 means the passage is gone or no longer readable; the API does not say which
  const [unavailable, setUnavailable] = useState(false);

  // Chat remounts this panel (key) for each citation, so state starts empty here
  useEffect(() => {
    if (citation.state !== "ok") return;
    let current = true;
    api.passage(citation.passage_id).then(
      (p) => current && setPassage(p),
      () => current && setUnavailable(true),
    );
    return () => {
      current = false;
    };
  }, [citation]);

  const location = [citation.heading_path, citation.page != null && `page ${citation.page}`]
    .filter(Boolean)
    .join(" · ");

  return (
    <aside className={styles.panel}>
      <header className={styles.panelHeader}>
        Source {citation.marker}
        <button type="button" className="iconButton" onClick={onClose} aria-label="Close source">
          <Icon name="close" />
        </button>
      </header>
      {citation.state === "document_removed" ? (
        <p className={styles.muted}>This document was removed.</p>
      ) : citation.state === "access_removed" || unavailable ? (
        <p className={styles.muted}>You no longer have access to this source.</p>
      ) : (
        <>
          <h2>{citation.document_title}</h2>
          {location && <p className={styles.location}>{location}</p>}
          {passage ? (
            <div className={styles.passage}>
              {passage.before && <p className={styles.context}>{passage.before}</p>}
              <p>
                <mark>{passage.text}</mark>
              </p>
              {passage.after && <p className={styles.context}>{passage.after}</p>}
            </div>
          ) : (
            <p className={styles.muted}>Loading…</p>
          )}
        </>
      )}
    </aside>
  );
}
