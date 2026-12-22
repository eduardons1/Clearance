"use client";

import { useEffect, useRef, useState } from "react";
import Icon from "@/components/Icon";
import styles from "./Composer.module.css";

export default function Composer({
  value,
  onChange,
  onSubmit,
  onStop,
  busy,
}: {
  value: string;
  onChange: (value: string) => void;
  onSubmit: (event: React.FormEvent) => void;
  onStop: () => void;
  busy: boolean;
}) {
  const input = useRef<HTMLTextAreaElement>(null);
  const [scrolls, setScrolls] = useState(false);

  // Collapse the height before reading it. With no padding on the field, the assigned
  // height matches the text, so a long line grows the box instead of opening the
  // Windows scrollbar arrows. Past the max height the bar stays hidden; the wheel still scrolls.
  useEffect(() => {
    const el = input.current;
    if (!el) return;
    el.style.height = "0px";
    const needed = el.scrollHeight;
    el.style.height = `${Math.min(needed, 200)}px`;
    const overflow = needed > 200;
    setScrolls((current) => (current === overflow ? current : overflow));
  }, [value]);

  return (
    <form className={styles.composer} onSubmit={onSubmit}>
      <textarea
        ref={input}
        className={`${styles.input} ${scrolls ? styles.scrolls : ""}`}
        value={value}
        maxLength={2000}
        rows={1}
        placeholder="Ask Clearance"
        aria-label="Question"
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            if (!busy) event.currentTarget.form?.requestSubmit();
          }
        }}
      />
      <div className={styles.actions}>
        {busy ? (
          <button
            type="button"
            className={`button ${styles.send}`}
            onClick={onStop}
            aria-label="Stop"
          >
            <Icon name="stop" />
          </button>
        ) : (
          <button
            type="submit"
            className={`button primary ${styles.send}`}
            disabled={!value.trim()}
            aria-label="Send"
          >
            <Icon name="send" />
          </button>
        )}
      </div>
    </form>
  );
}
