// Typed access to the Clearance API. Requests go to the same origin; next.config.ts
// forwards /api/* to the backend, so the browser needs no CORS and no API URL.
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type Document = Schemas["Document"];
export type DemoUser = Schemas["DemoUser"];
export type Passage = Schemas["PassageDetail"];
export type Citation = Schemas["Citation"];
export type Message = Schemas["Message"];
export type Conversation = Schemas["Conversation"];

// The chat stream is SSE, which OpenAPI does not describe (contracts/api.md)
export type ChatEvent =
  | { event: "meta"; data: { conversation_id: string; message_id: string } }
  | { event: "token"; data: { text: string } }
  | { event: "done"; data: { content: string; citations: Citation[]; not_found: boolean } }
  | { event: "error"; data: { message: string } };

// shortcut(M2): the demo identity is picked in the browser and sent as a header
export const DEMO_USER_KEY = "clearance.demoUser";

export function demoUser(): string {
  return localStorage.getItem(DEMO_USER_KEY) ?? "analyst";
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("X-Demo-User", demoUser());
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    // validation errors (422) carry a list, not a message
    const detail = typeof body?.detail === "string" ? body.detail : response.statusText;
    throw new ApiError(response.status, detail);
  }
  return response;
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  return (await request(path, init)).json();
}

export const api = {
  demoUsers: () => json<DemoUser[]>("/api/demo-users"),
  me: () => json<DemoUser>("/api/me"),
  documents: () => json<Document[]>("/api/documents"),
  upload: (file: File, groups: string[]) => {
    const form = new FormData();
    form.append("file", file);
    for (const group of groups) form.append("groups", group);
    return json<Document>("/api/documents", { method: "POST", body: form });
  },
  deleteDocument: async (id: string) => {
    await request(`/api/documents/${id}`, { method: "DELETE" });
  },
  passage: (id: string) => json<Passage>(`/api/passages/${id}`),
  conversation: (id: string) => json<Conversation>(`/api/conversations/${id}`),
};

// EventSource cannot POST, so the stream is read from fetch and parsed here (R13)
export async function* chat(
  question: string,
  conversationId: string | null,
  signal?: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const response = await request("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, conversation_id: conversationId }),
    signal,
  });
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value.replace(/\r\n/g, "\n");
    let end;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      let event = "";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (event) yield { event, data: JSON.parse(data) } as ChatEvent;
    }
  }
}
