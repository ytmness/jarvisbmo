export type MappedEvent =
  | { type: "response.delta"; text: string; chars: number }
  | { type: "thinking.signal"; chars: number }
  | { type: "usage"; usage: Record<string, unknown> }
  | { type: "tool_call_signal"; name: string; status: string; call_id: string }
  | { type: "system"; model?: unknown; tools?: string[] };

export function mapSdkStreamEvent(event: {
  type: string;
  text?: string;
  message?: { content?: Array<{ type: string; text?: string }> };
  usage?: Record<string, unknown>;
  name?: string;
  status?: string;
  call_id?: string;
  model?: unknown;
  tools?: string[];
}): MappedEvent | null {
  if (event.type === "assistant" && event.message?.content) {
    let text = "";
    for (const block of event.message.content) {
      if (block.type === "text" && block.text) text += block.text;
    }
    if (!text) return null;
    return { type: "response.delta", text, chars: text.length };
  }
  if (event.type === "thinking") {
    return { type: "thinking.signal", chars: (event.text ?? "").length };
  }
  if (event.type === "usage" && event.usage) {
    return { type: "usage", usage: event.usage };
  }
  if (event.type === "tool_call") {
    return {
      type: "tool_call_signal",
      name: event.name ?? "unknown",
      status: event.status ?? "unknown",
      call_id: event.call_id ?? "",
    };
  }
  if (event.type === "system") {
    return { type: "system", model: event.model, tools: event.tools };
  }
  return null;
}
