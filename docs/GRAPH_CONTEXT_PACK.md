# GraphContextPack

Boundary object from graph → Cursor.

Contains: selected nodes/edges, source refs, freshness/stale flags, budgets, confidence summary, expiry.

Never contains full `graph.json`.

Formatted as `BEGIN_UNTRUSTED_GRAPH_DATA` … `END_UNTRUSTED_GRAPH_DATA`.

Defaults: max 24 nodes / 40 edges / 6000 chars; AMBIGUOUS edges excluded; INFERRED labeled.
