"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import CitationChip from "@/components/chat/CitationChip";
import Composer from "@/components/chat/Composer";
import SourcesPanel from "@/components/chat/SourcesPanel";
import GhostFibers from "@/components/vendor/GhostFibers";
import SignalOrb from "@/components/vendor/SignalOrb";
import { api, chat, type Citation, type DemoUser } from "@/lib/api";
import { roleLabel } from "@/lib/roles";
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
  const [me, setMe] = useState<DemoUser | null>(null);
  const [fibers, setFibers] = useState<"visible" | "leaving" | "gone">("visible");
  const [rising, setRising] = useState(false);
  const [cover, setCover] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const abort = useRef<AbortController | null>(null);
  const composerAnchor = useRef<HTMLDivElement>(null);
  const firstQuestion = useRef<HTMLDivElement>(null);
  const solidRise = useRef<HTMLDivElement>(null);
  const dock = useRef<HTMLDivElement>(null);
  const launchTop = useRef<number | null>(null);

  useEffect(() => {
    api.me().then(setMe, () => setMe(null));
  }, []);

  // braces: newer browsers return a Promise from scrollIntoView, and an effect must
  // return nothing or a cleanup function
  useEffect(() => {
    if (rising) return;
    end.current?.scrollIntoView({ block: "end" });
  }, [turns, rising]);

  // The first question and a solid gray sheet rise together.
  // The fiber field stays put until that rise finishes, then fades.
  useLayoutEffect(() => {
    const card = firstQuestion.current;
    const sheet = solidRise.current;
    const dockEl = dock.current;
    if (!rising || !card || !sheet || launchTop.current == null) return;
    const delta = launchTop.current - card.getBoundingClientRect().top;
    card.style.setProperty("--rise", `${delta}px`);
    card.classList.add(styles.rising);
    if (dockEl) {
      const chatBottom = dockEl.parentElement?.getBoundingClientRect().bottom ?? window.innerHeight;
      const dockDelta = chatBottom - dockEl.getBoundingClientRect().top + 12;
      dockEl.style.setProperty("--dock-rise", `${dockDelta}px`);
      dockEl.classList.add(styles.dockRising);
    }
    card.getBoundingClientRect();
    const frame = requestAnimationFrame(() => {
      card.classList.add(styles.risen);
      sheet.classList.add(styles.solidRisen);
      dockEl?.classList.add(styles.dockRisen);
    });
    const finishRise = () => {
      card.classList.remove(styles.rising, styles.risen);
      card.style.removeProperty("--rise");
      dockEl?.classList.remove(styles.dockRising, styles.dockRisen);
      dockEl?.style.removeProperty("--dock-rise");
      setRising(false);
      setFibers((current) => (current === "visible" ? "leaving" : current));
    };
    const finish = (event: TransitionEvent) => {
      if (event.propertyName !== "transform") return;
      finishRise();
    };
    card.addEventListener("transitionend", finish);
    const fallback = window.setTimeout(finishRise, 700);
    return () => {
      cancelAnimationFrame(frame);
      card.removeEventListener("transitionend", finish);
      window.clearTimeout(fallback);
    };
  }, [rising]);

  // transitionend can miss if the tab is hidden; this still drops the canvas after the fade
  useEffect(() => {
    if (fibers !== "leaving") return;
    const timer = window.setTimeout(() => {
      setFibers("gone");
      setCover(false);
    }, 2000);
    return () => window.clearTimeout(timer);
  }, [fibers]);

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
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (turns.length === 0 && !reduce) {
      launchTop.current = composerAnchor.current?.getBoundingClientRect().top ?? null;
      setCover(true);
      setRising(true);
    } else if (fibers === "visible") {
      setFibers(reduce ? "gone" : "leaving");
    }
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
  const cargo = me ? roleLabel(me.id, me.name) : null;
  const welcome = cargo ? `How can I help you, ${cargo}?` : "How can I help you?";

  const composer = (
    <Composer
      value={question}
      onChange={setQuestion}
      onSubmit={ask}
      onStop={stop}
      busy={busy}
    />
  );

  return (
    <div className={styles.layout}>
      <div className={`${styles.chat} ${empty ? styles.centered : ""}`}>
        {fibers !== "gone" && (
          <div
            className={`${styles.fibersHost} ${fibers === "leaving" ? styles.fibersLeaving : ""}`}
            aria-hidden="true"
            onTransitionEnd={(event) => {
              if (event.propertyName === "opacity" && fibers === "leaving") {
                setFibers("gone");
                setCover(false);
              }
            }}
          >
            <GhostFibers
              glowColor="#a3a3a3"
              layers={3}
              twist={1.2}
              threads={72}
              fiberStyle="dots"
              depthOfField={0.85}
              hoverEffect="focus"
              intro
              mouseInteraction
              lineColor="#f5f5f5"
              secondaryColor="#737373"
              gradient="depth"
              waves={1}
              volume={0.7}
              spread={1}
              scale={1}
              rotation={18}
              perspective={0.65}
              density={1}
              thickness={1}
              tips={0}
              foldGlow={1}
              speed={0.5}
              flow={0.4}
              rollSpeed={0.15}
              focusDepth={0}
              particles={0.5}
              sparkle={0.5}
              glow={0.8}
              brightness={1}
              vignette={0.3}
              grain={0.06}
              mouseStrength={1}
              pulseOnClick
              lightMode={false}
            />
          </div>
        )}
        {cover && <div ref={solidRise} className={styles.solidRise} aria-hidden="true" />}
        {empty ? (
          <div className={styles.hero}>
            <h1 className={styles.welcome}>{welcome}</h1>
            <div className={styles.composerWrap} ref={composerAnchor}>
              {composer}
            </div>
            <p className={styles.disclaimer}>
              Answers cite only documents you can read.
            </p>
          </div>
        ) : (
          <>
            <div className={styles.turns}>
              <div className={styles.thread}>
                {turns.map((turn, i) => (
                  <div
                    key={i}
                    ref={i === 0 ? firstQuestion : undefined}
                    className={turn.role === "user" ? styles.user : styles.assistant}
                  >
                    {turn.error ? (
                      <p className={styles.error}>{turn.error}</p>
                    ) : turn.streaming && !visible(turn.content) && !turn.notFound && !rising ? (
                      <div className={styles.thinking}>
                        <SignalOrb
                          state="thinking"
                          size={28}
                          color="#2852f5"
                          highlight="#7ec9ff"
                          speed={1}
                          intensity={1}
                          sensitivity={1}
                          followPointer
                          paused={false}
                          ariaLabel="Thinking"
                        />
                        Thinking…
                      </div>
                    ) : (
                      <p className={turn.notFound ? styles.notFound : undefined}>
                        {turn.notFound ? NOT_FOUND : withChips(turn, setSource)}
                      </p>
                    )}
                  </div>
                ))}
                <div ref={end} />
              </div>
            </div>
            <div className={styles.dock} ref={dock}>
              {composer}
              <p className={styles.disclaimer}>
                Answers cite only documents you can read.
              </p>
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
