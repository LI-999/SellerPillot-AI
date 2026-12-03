import { clearToken, getToken } from "./client";
import { apiRequest } from "./client";
import type { ConversationDetail, ConversationSummary } from "../types/api";

export interface ParsedSseEvent {
  event: string;
  data: string;
}

export function extractSseEvents(buffer: string): { events: ParsedSseEvent[]; rest: string } {
  const events: ParsedSseEvent[] = [];
  let remaining = buffer;
  let separator = remaining.indexOf("\n\n");
  while (separator >= 0) {
    const block = remaining.slice(0, separator);
    remaining = remaining.slice(separator + 2);
    const parsed = parseSseBlock(block);
    if (parsed) {
      events.push(parsed);
    }
    separator = remaining.indexOf("\n\n");
  }
  return { events, rest: remaining };
}

export function parseSseBlock(block: string): ParsedSseEvent | null {
  let event = "message";
  const dataLines: string[] = [];
  for (const rawLine of block.split("\n")) {
    if (!rawLine || rawLine.startsWith(":")) {
      continue;
    }
    if (rawLine.startsWith("event:")) {
      event = rawLine.slice(6).trim();
    } else if (rawLine.startsWith("data:")) {
      dataLines.push(rawLine.slice(5).trimStart());
    }
  }
  if (dataLines.length === 0 && event === "message") {
    return null;
  }
  return { event, data: dataLines.join("\n") };
}

export interface AgentStreamCallbacks {
  onMeta?: (data: { conversation_id: string }) => void;
  onToolStart?: (data: { run_id: string; tool: string; input: Record<string, unknown> | null }) => void;
  onToolEnd?: (data: { run_id: string; tool: string; status: string; summary: string }) => void;
  onToken?: (data: { content: string }) => void;
  onDone?: (data: { conversation_id: string }) => void;
  onError?: (data: { message: string }) => void;
}

function parseData<T>(event: ParsedSseEvent): T | null {
  try {
    return JSON.parse(event.data) as T;
  } catch {
    return null;
  }
}

export async function streamAgentChat(
  payload: { message: string; conversation_id?: string },
  callbacks: AgentStreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream"
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch("/api/v1/agent/chat", {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
    signal
  });
  if (response.status === 401) {
    clearToken();
    window.location.assign("/login");
    throw new Error("登录已过期");
  }
  if (!response.ok || !response.body) {
    const errorPayload = (await response.json().catch(() => null)) as { message?: string } | null;
    throw new Error(errorPayload?.message || `对话请求失败 (${response.status})`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatch = (event: ParsedSseEvent): void => {
    if (event.event === "meta") {
      const data = parseData<{ conversation_id: string }>(event);
      if (data) callbacks.onMeta?.(data);
      return;
    }
    if (event.event === "tool_start") {
      const data = parseData<{ run_id: string; tool: string; input: Record<string, unknown> | null }>(event);
      if (data) callbacks.onToolStart?.(data);
      return;
    }
    if (event.event === "tool_end") {
      const data = parseData<{ run_id: string; tool: string; status: string; summary: string }>(event);
      if (data) callbacks.onToolEnd?.(data);
      return;
    }
    if (event.event === "token") {
      const data = parseData<{ content: string }>(event);
      if (data) callbacks.onToken?.(data);
      return;
    }
    if (event.event === "done") {
      const data = parseData<{ conversation_id: string }>(event);
      if (data) callbacks.onDone?.(data);
      return;
    }
    if (event.event === "error") {
      const data = parseData<{ message: string }>(event);
      callbacks.onError?.({ message: data?.message ?? "AI 助手返回异常" });
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        buffer += decoder.decode();
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      buffer = buffer.replace(/\r\n/g, "\n");
      const parsed = extractSseEvents(buffer);
      buffer = parsed.rest;
      parsed.events.forEach(dispatch);
    }
    if (buffer.trim()) {
      const parsed = extractSseEvents(`${buffer}\n\n`);
      parsed.events.forEach(dispatch);
    }
  } finally {
    reader.releaseLock();
  }
}

export function listConversations(limit = 30): Promise<ConversationSummary[]> {
  return apiRequest<ConversationSummary[]>(`/agent/conversations?limit=${limit}`);
}

export function getConversation(conversationId: string): Promise<ConversationDetail> {
  return apiRequest<ConversationDetail>(`/agent/conversations/${conversationId}`);
}
