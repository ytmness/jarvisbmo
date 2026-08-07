/** In-memory LocalAgentStore for ephemeral general-assistant sessions. */

type AnyDoc = Record<string, unknown>;

function paginate<T>(items: T[], cursor?: string, limit = 50): { items: T[]; nextCursor?: string } {
  const start = cursor ? Number(cursor) : 0;
  const slice = items.slice(start, start + limit);
  const next = start + limit < items.length ? String(start + limit) : undefined;
  return { items: slice, nextCursor: next };
}

export function createMemoryLocalAgentStore() {
  const agents = new Map<string, AnyDoc>();
  const checkpoints = new Map<string, AnyDoc>();
  const runs = new Map<string, AnyDoc>();
  const runEvents = new Map<string, AnyDoc[]>();

  return {
    agents: {
      async get(id: string) {
        return agents.get(id) ?? null;
      },
      async put(doc: AnyDoc) {
        agents.set(String(doc.id ?? doc.agentId), doc);
      },
      async delete(id: string) {
        agents.delete(id);
      },
      async list(opts: { cursor?: string; limit?: number } = {}) {
        return paginate([...agents.values()], opts.cursor, opts.limit);
      },
    },
    checkpoints: {
      async get(id: string) {
        return checkpoints.get(id) ?? null;
      },
      async put(doc: AnyDoc) {
        checkpoints.set(String(doc.id ?? doc.blobId), doc);
      },
      async delete(id: string) {
        checkpoints.delete(id);
      },
    },
    runs: {
      async get(id: string) {
        return runs.get(id) ?? null;
      },
      async put(doc: AnyDoc) {
        runs.set(String(doc.id ?? doc.runId), doc);
      },
      async delete(id: string) {
        runs.delete(id);
      },
      async list(opts: { cursor?: string; limit?: number } = {}) {
        return paginate([...runs.values()], opts.cursor, opts.limit);
      },
    },
    runEvents: {
      async append(runId: string, event: AnyDoc) {
        const list = runEvents.get(runId) ?? [];
        list.push(event);
        runEvents.set(runId, list);
        return { offset: list.length - 1 };
      },
      async list(runId: string, opts: { afterOffset?: number; limit?: number } = {}) {
        const list = runEvents.get(runId) ?? [];
        const after = opts.afterOffset ?? -1;
        const sliced = list.slice(after + 1, after + 1 + (opts.limit ?? 100));
        return {
          items: sliced,
          nextOffset: after + sliced.length,
        };
      },
    },
  };
}
