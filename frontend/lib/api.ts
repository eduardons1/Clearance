// Typed access to the Clearance API. Requests go to the same origin; next.config.ts
// forwards /api/* to the backend, so the browser needs no CORS and no API URL.
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type Document = Schemas["Document"];
export type User = Schemas["User"];
export type Passage = Schemas["PassageDetail"];
export type Citation = Schemas["Citation"];
export type AdminUser = Schemas["AdminUser"];
export type AdminGroup = Schemas["AdminGroup"];
export type InviteCreated = Schemas["InviteCreated"];

// The chat stream is SSE, which OpenAPI does not describe (contracts/api.md)
type ChatEvent =
  | { event: "meta"; data: { conversation_id: string; message_id: string } }
  | { event: "token"; data: { text: string } }
  | { event: "done"; data: { content: string; citations: Citation[]; not_found: boolean } }
  | { event: "error"; data: { message: string } };

const PUBLIC_PATHS = new Set(["/login", "/activate"]);

class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

function redirectIfSignedOut(path: string, status: number) {
  if (status !== 401 || typeof window === "undefined") return;
  if (PUBLIC_PATHS.has(window.location.pathname)) return;
  if (path === "/api/login" || path.startsWith("/api/activate")) return;
  window.location.assign("/login");
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const response = await fetch(path, { ...init, credentials: "same-origin" });
  if (!response.ok) {
    redirectIfSignedOut(path, response.status);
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

function post<T>(path: string, body: unknown): Promise<T> {
  return json<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const api = {
  me: () => json<User>("/api/me"),
  login: (username: string, password: string) =>
    post<Schemas["ActivatedUser"]>("/api/login", { username, password }),
  logout: async () => {
    await request("/api/logout", { method: "POST" });
  },
  activateSetup: (code: string, username: string, password: string) =>
    post<Schemas["ActivatedUser"]>("/api/activate/setup", { code, username, password }),
  activateInvite: (username: string, key: string, password: string) =>
    post<Schemas["ActivatedUser"]>("/api/activate/invite", { username, key, password }),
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
  adminUsers: () => json<AdminUser[]>("/api/admin/users"),
  adminGroups: () => json<AdminGroup[]>("/api/admin/groups"),
  invite: (body: {
    username: string;
    role: string;
    may_upload: boolean;
    groups: string[];
  }) => post<InviteCreated>("/api/admin/users", body),
  createGroup: (key: string, name: string) =>
    post<AdminGroup>("/api/admin/groups", { key, name }),
  resetKey: (userId: string) =>
    post<Schemas["ResetKeyResponse"]>(`/api/admin/users/${userId}/reset-key`, {}),
  cancelInvite: async (userId: string) => {
    await request(`/api/admin/users/${userId}/invite`, { method: "DELETE" });
  },
  setAccess: (userId: string, groups: string[], mayUpload: boolean) =>
    json<AdminUser>(`/api/admin/users/${userId}/access`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ groups, may_upload: mayUpload }),
    }),
  deactivate: (userId: string) =>
    post<AdminUser>(`/api/admin/users/${userId}/deactivate`, {}),
  activateUser: (userId: string) =>
    post<AdminUser>(`/api/admin/users/${userId}/activate`, {}),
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
