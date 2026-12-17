"use client";

import { useEffect, useRef, useState } from "react";
import CitationChip from "@/components/CitationChip";
import SourcesPanel from "@/components/SourcesPanel";
import { chat, type Citation } from "@/lib/api";
import styles from "./Chat.module.css";

type Turn = {
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  notFound?: boolean;
  error?: string;
  streaming?: boolean;
};

// Reasoning models (qwen3) stream a <think> block first; the server drops it from the final
// answer, so hide it while streaming too, including a block that is still open.
const visible = (text: string) => text.replace(/<think>[\s\S]*?(<\/think>\s*|$)/g, "");

// Markers become chips once `done` brings the verified citations; while streaming they stay text
function withChips(turn: Turn, onOpen: (citation: Citation) => void) {
  const byMarker = new Map(turn.citations.map((c) => [c.marker, c]));
  return visible(turn.content)
    .split(/(\[\d+\])/)
    .map((part, i) => {
      const citation = byMarker.get(Number(/^\[(\d+)\]$/.exec(part)?.[1]));
      return citation ? <CitationChip key={i} citation={citation} onOpen={onOpen} /> : part;
    });
}

export default function Chat() {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState<Citation | null>(null);
  const end = useRef<HTMLDivElement>(null);

  // braces: newer browsers return a Promise from scrollIntoView, and an effect must
  // return nothing or a cleanup function
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [turns]);

  // every update goes to the assistant turn that is being streamed, the last one
  function updateLast(change: (turn: Turn) => Turn) {
    setTurns((all) => [...all.slice(0, -1), change(all[all.length - 1])]);
  }

  async function ask(event: React.FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || busy) return;
    setQuestion("");
    setBusy(true);
    setTurns((all) => [
      ...all,
      { role: "user", content: text, citations: [] },
      { role: "assistant", content: "", citations: [], streaming: true },
    ]);
    try {
      for await (const { event, data } of chat(text, conversationId)) {
        if (event === "meta") setConversationId(data.conversation_id);
        else if (event === "token") updateLast((t) => ({ ...t, content: t.content + data.text }));
        else if (event === "done")
          // the verified text replaces what was streamed (invalid markers removed)
          updateLast(() => ({
            role: "assistant",
            content: data.content,
            citations: data.citations,
            notFound: data.not_found,
          }));
        else if (event === "error") updateLast((t) => ({ ...t, error: data.message }));
      }
    } catch (error) {
      updateLast((t) => ({ ...t, error: (error as Error).message }));
    } finally {
      updateLast((t) => ({ ...t, streaming: false }));
      setBusy(false);
    }
  }

  return (
    <div className={styles.layout}>
      <div className={styles.chat}>
        <div className={styles.turns}>
          {turns.length === 0 && (
            <p className={styles.empty}>Ask a question about the documents you can read.</p>
          )}
          {turns.map((turn, i) => (
            <div key={i} className={turn.role === "user" ? styles.user : styles.assistant}>
              {turn.error ? (
                <p className={styles.error}>{turn.error}</p>
              ) : (
                <p className={turn.notFound ? styles.notFound : undefined}>
                  {visible(turn.content)
                    ? withChips(turn, setSource)
                    : turn.streaming && "Thinking…"}
                </p>
              )}
            </div>
          ))}
          <div ref={end} />
        </div>
        <form className={styles.ask} onSubmit={ask}>
          <textarea
            value={question}
            maxLength={2000}
            rows={2}
            placeholder="Ask a question…"
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) ask(event);
            }}
          />
          <button type="submit" disabled={busy || !question.trim()}>
            Ask
          </button>
        </form>
      </div>
      {source && (
        <SourcesPanel
          key={`${source.marker}:${source.passage_id}`}
          citation={source}
          onClose={() => setSource(null)}
        />
      )}
    </div>
  );
}
