"use client";

import { useEffect, useRef, useState } from "react";
import CitationChip from "@/components/chat/CitationChip";
import Composer from "@/components/chat/Composer";
import SourcesPanel from "@/components/chat/SourcesPanel";
import { api, chat, type Citation, type User } from "@/lib/api";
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

const NOT_FOUND = "I could not find this in the documents you have access to.";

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
  const [me, setMe] = useState<User | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    api.me().then(setMe, () => setMe(null));
  }, []);

  // braces: newer browsers return a Promise from scrollIntoView, and an effect must
  // return nothing or a cleanup function
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [turns]);

  // every update goes to the assistant turn that is being streamed, the last one
  function updateLast(change: (turn: Turn) => Turn) {
    setTurns((all) => [...all.slice(0, -1), change(all[all.length - 1])]);
  }

  function stop() {
    abort.current?.abort();
  }

  async function ask(event: React.FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || busy) return;
    setQuestion("");
    setBusy(true);
    const controller = new AbortController();
    abort.current = controller;
    setTurns((all) => [
      ...all,
      { role: "user", content: text, citations: [] },
      { role: "assistant", content: "", citations: [], streaming: true },
    ]);
    try {
      for await (const { event, data } of chat(text, conversationId, controller.signal)) {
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
      if ((error as Error).name === "AbortError") {
        updateLast((t) => ({
          ...t,
          content: t.content || "Response stopped.",
          streaming: false,
        }));
      } else {
        updateLast((t) => ({ ...t, error: (error as Error).message }));
      }
    } finally {
      updateLast((t) => ({ ...t, streaming: false }));
      setBusy(false);
      abort.current = null;
    }
  }

  const empty = turns.length === 0;
  const welcome = me ? `How can I help you, ${me.name}?` : "How can I help you?";

  const composer = (
    <Composer value={question} onChange={setQuestion} onSubmit={ask} onStop={stop} busy={busy} />
  );

  return (
    <div className={styles.layout}>
      <div className={styles.chat}>
        {empty ? (
          <div className={styles.empty}>
            <h1 className={styles.welcome}>{welcome}</h1>
            {composer}
            <p className={styles.disclaimer}>Answers cite only documents you can read.</p>
          </div>
        ) : (
          <>
            <div className={styles.turns}>
              <div className={styles.thread}>
                {turns.map((turn, i) => (
                  <div key={i} className={turn.role === "user" ? styles.user : styles.assistant}>
                    {turn.error ? (
                      <p className="error" role="alert">
                        {turn.error}
                      </p>
                    ) : turn.streaming && !visible(turn.content) ? (
                      <p className={styles.muted} role="status">
                        Thinking…
                      </p>
                    ) : turn.notFound ? (
                      <p className={styles.muted}>{NOT_FOUND}</p>
                    ) : (
                      <p>{withChips(turn, setSource)}</p>
                    )}
                  </div>
                ))}
                <div ref={end} />
              </div>
            </div>
            <div className={styles.dock}>
              {composer}
              <p className={styles.disclaimer}>Answers cite only documents you can read.</p>
            </div>
          </>
        )}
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
