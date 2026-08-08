/**
 * In-memory LocalAgentStore for ephemeral general-assistant sessions.
 * Matches @cursor/sdk LocalAgentStore (create/update/get/list/delete shapes).
 */

import type {
  LocalAgentDocument,
  LocalAgentRunDocument,
  LocalAgentRunEventDocument,
  LocalAgentStore,
  LocalAgentStoreListResult,
} from "@cursor/sdk";

type CheckpointKey = `${string}:${string}`;

function checkpointKey(agentId: string, blobId: string): CheckpointKey {
  return `${agentId}:${blobId}`;
}

function paginateById<T extends { id: string }>(
  items: T[],
  cursor: string | undefined,
  limit: number,
): LocalAgentStoreListResult<T> {
  const sorted = [...items].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  const start = cursor ? sorted.findIndex((x) => x.id > cursor) : 0;
  const from = start < 0 ? sorted.length : start;
  const slice = sorted.slice(from, from + limit);
  const nextCursor = from + limit < sorted.length ? slice[slice.length - 1]?.id : undefined;
  return { items: slice, nextCursor };
}

export function createMemoryLocalAgentStore(): LocalAgentStore {
  const agents = new Map<string, LocalAgentDocument>();
  const checkpoints = new Map<CheckpointKey, Uint8Array>();
  const runs = new Map<string, LocalAgentRunDocument>();
  const runEvents = new Map<string, LocalAgentRunEventDocument[]>();

  return {
    agents: {
      async get(input) {
        return agents.get(input.agentId) ?? null;
      },
      async create(input) {
        agents.set(input.agent.agentId, input.agent);
        return input.agent;
      },
      async update(input) {
        agents.set(input.agent.agentId, input.agent);
        return input.agent;
      },
      async delete(input) {
        const ids = input.filter.agentIds;
        const cwd = input.filter.cwd;
        for (const [id, doc] of [...agents.entries()]) {
          if (ids && ids.length > 0 && !ids.includes(id)) continue;
          if (cwd && doc.cwd !== cwd) continue;
          agents.delete(id);
        }
      },
      async list(input = {}) {
        const filter = input.filter ?? {};
        const limit = filter.limit ?? 50;
        let docs = [...agents.values()];
        if (filter.cwd) {
          docs = docs.filter((d) => d.cwd === filter.cwd);
        }
        const keyed = docs.map((d) => ({ id: d.agentId, value: d }));
        const page = paginateById(keyed, filter.cursor, limit);
        return {
          items: page.items.map((x) => x.value),
          nextCursor: page.nextCursor,
        };
      },
    },
    checkpoints: {
      async get(input) {
        return checkpoints.get(checkpointKey(input.agentId, input.blobId)) ?? null;
      },
      async create(input) {
        checkpoints.set(checkpointKey(input.agentId, input.blobId), input.data);
      },
      async update(input) {
        checkpoints.set(checkpointKey(input.agentId, input.blobId), input.data);
      },
      async delete(input) {
        const agentIds = input.filter.agentIds;
        const blobIds = input.filter.blobIds;
        for (const key of [...checkpoints.keys()]) {
          const [agentId, blobId] = key.split(":") as [string, string];
          if (agentIds && agentIds.length > 0 && !agentIds.includes(agentId)) continue;
          if (blobIds && blobIds.length > 0 && !blobIds.includes(blobId)) continue;
          checkpoints.delete(key);
        }
      },
      async list(input = {}) {
        const filter = input.filter ?? {};
        const limit = filter.limit ?? 50;
        let keys = [...checkpoints.keys()];
        if (filter.agentIds && filter.agentIds.length > 0) {
          const set = new Set(filter.agentIds);
          keys = keys.filter((k) => set.has(k.split(":")[0]!));
        }
        if (filter.blobIds && filter.blobIds.length > 0) {
          const set = new Set(filter.blobIds);
          keys = keys.filter((k) => set.has(k.split(":")[1]!));
        }
        const keyed = keys.map((k) => ({ id: k.split(":")[1]!, value: k.split(":")[1]! }));
        const page = paginateById(keyed, filter.cursor, limit);
        return {
          items: page.items.map((x) => x.value),
          nextCursor: page.nextCursor,
        };
      },
    },
    runs: {
      async get(input) {
        const run = runs.get(input.runId);
        if (!run || run.agentId !== input.agentId) return null;
        return run;
      },
      async create(input) {
        runs.set(input.run.runId, input.run);
        return input.run;
      },
      async update(input) {
        runs.set(input.run.runId, input.run);
        return input.run;
      },
      async delete(input) {
        const agentIds = input.filter.agentIds;
        const runIds = input.filter.runIds;
        for (const [id, run] of [...runs.entries()]) {
          if (agentIds && agentIds.length > 0 && !agentIds.includes(run.agentId)) continue;
          if (runIds && runIds.length > 0 && !runIds.includes(id)) continue;
          runs.delete(id);
        }
      },
      async list(input = {}) {
        const filter = input.filter ?? {};
        const limit = filter.limit ?? 50;
        let docs = [...runs.values()];
        if (filter.agentIds && filter.agentIds.length > 0) {
          const set = new Set(filter.agentIds);
          docs = docs.filter((r) => set.has(r.agentId));
        }
        if (filter.runIds && filter.runIds.length > 0) {
          const set = new Set(filter.runIds);
          docs = docs.filter((r) => set.has(r.runId));
        }
        const keyed = docs.map((d) => ({ id: d.runId, value: d }));
        const page = paginateById(keyed, filter.cursor, limit);
        return {
          items: page.items.map((x) => x.value),
          nextCursor: page.nextCursor,
        };
      },
    },
    runEvents: {
      async append(input) {
        const list = runEvents.get(input.runId) ?? [];
        if (input.idempotencyKey) {
          const existing = list.find((e) => e.idempotencyKey === input.idempotencyKey);
          if (existing) return existing;
        }
        const seq = list.length;
        const doc: LocalAgentRunEventDocument = {
          runId: input.runId,
          seq,
          offset: String(seq),
          eventType: input.eventType,
          payload: input.payload ?? null,
          payloadRef: input.payloadRef ?? null,
          idempotencyKey: input.idempotencyKey ?? null,
          createdAt: Date.now(),
        };
        list.push(doc);
        runEvents.set(input.runId, list);
        return doc;
      },
      async list(input) {
        const list = runEvents.get(input.runId) ?? [];
        const after =
          input.afterOffset == null || input.afterOffset === ""
            ? -1
            : Number(input.afterOffset);
        const limit = input.limit ?? 100;
        const sliced = list.filter((e) => e.seq > after).slice(0, limit);
        const last = sliced[sliced.length - 1];
        return {
          items: sliced,
          nextOffset: last ? last.offset : undefined,
        };
      },
      async delete(input) {
        const runIds = input.filter.runIds;
        if (!runIds || runIds.length === 0) {
          runEvents.clear();
          return;
        }
        for (const id of runIds) {
          runEvents.delete(id);
        }
      },
    },
  };
}
