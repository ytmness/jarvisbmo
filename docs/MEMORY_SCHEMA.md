# Memory Schema

Frontmatter:

```yaml
jarvis_id: <uuid>
type: decision|project|procedure|idea|summary|reference
title: ...
created: ISO-8601
updated: ISO-8601
source: user_explicit|jarvis_summary|manual|imported
sensitivity: normal|private|restricted
tags: [...]
```

`jarvis_id` is stable identity. Notes without it are external/manual and not auto-modified in Phase 5.
