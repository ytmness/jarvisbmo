const SECRET_KEYS = new Set([
  "api_key",
  "apikey",
  "token",
  "authorization",
  "cookie",
  "credential",
  "secret",
  "password",
  "cursor_api_key",
]);

export function redactValue(key: string, value: unknown): unknown {
  const lower = key.toLowerCase();
  if (SECRET_KEYS.has(lower) || lower.includes("api_key") || lower.includes("secret")) {
    return "[REDACTED]";
  }
  if (typeof value === "string" && value.startsWith("crsr_")) {
    return "[REDACTED]";
  }
  if (Array.isArray(value)) {
    return value.map((v, i) => redactValue(String(i), v));
  }
  if (value && typeof value === "object") {
    return redactObject(value as Record<string, unknown>);
  }
  return value;
}

export function redactObject(obj: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(obj)) {
    out[k] = redactValue(k, v);
  }
  return out;
}

export function safeErrorMessage(err: unknown): string {
  const msg = err instanceof Error ? err.message : String(err);
  return msg.replace(/crsr_[A-Za-z0-9]+/g, "[REDACTED]").replace(/sk-[A-Za-z0-9]+/g, "[REDACTED]");
}
