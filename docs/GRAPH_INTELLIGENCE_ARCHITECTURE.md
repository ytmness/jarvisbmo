# Graph Intelligence Architecture

```text
Source files (SOT)
    ↓ extract --code-only (admin)
Derived graph artifacts (untrusted index)
    ↓ GraphJsonReader
CodeGraphService
    ↓ GraphContextBuilder / SourceSnippetService
developer-assistant → Cursor
```

Planes remain separate:

| Plane | Responsibility |
|-------|----------------|
| Memory / Obsidian | Human knowledge |
| CodeGraph / Graphify | Derived technical structure |
| Cursor | Reasoning only |

Forbidden:

- Graphify → Obsidian write
- Obsidian → `graph.json` mutation
- Cursor → Graphify MCP / CLI / raw `graph.json`
- Semantic Graphify backends, embeddings, cloud graph DBs
