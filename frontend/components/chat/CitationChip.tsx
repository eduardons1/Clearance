import type { Citation } from "@/lib/api";
import styles from "./CitationChip.module.css";

export default function CitationChip({
  citation,
  onOpen,
}: {
  citation: Citation;
  onOpen: (citation: Citation) => void;
}) {
  const removed = citation.state !== "ok";
  return (
    <button
      type="button"
      className={removed ? `${styles.chip} ${styles.chipRemoved}` : styles.chip}
      title={removed ? "Source unavailable" : citation.document_title}
      onClick={() => onOpen(citation)}
    >
      {citation.marker}
    </button>
  );
}
