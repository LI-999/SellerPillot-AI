import { describe, expect, it } from "vitest";
import { extractSseEvents, parseSseBlock } from "./agent";

describe("SSE parser", () => {
  it("buffers an event split across chunks", () => {
    const first = 'event: token\ndata: {"content":"你';
    const initial = extractSseEvents(first);
    expect(initial.events).toHaveLength(0);
    expect(initial.rest).toBe(first);

    const second = extractSseEvents(`${initial.rest}好"}\n\n`);
    expect(second.events).toHaveLength(1);
    expect(second.events[0].event).toBe("token");
    expect(JSON.parse(second.events[0].data)).toEqual({ content: "你好" });
    expect(second.rest).toBe("");
  });

  it("parses multiple frames and preserves multiline data", () => {
    const parsed = extractSseEvents(
      'event: meta\ndata: {"conversation_id":"c1"}\n\nevent: token\ndata: line1\ndata: line2\n\n'
    );
    expect(parsed.events).toEqual([
      { event: "meta", data: '{"conversation_id":"c1"}' },
      { event: "token", data: "line1\nline2" }
    ]);
  });

  it("handles error events and ignores empty or comment-only blocks", () => {
    expect(parseSseBlock(": keep-alive")).toBeNull();
    expect(parseSseBlock("event: error\ndata: {\"message\":\"模型不可用\"}")).toEqual({
      event: "error",
      data: '{"message":"模型不可用"}'
    });
  });
});
