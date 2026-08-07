# Threat Model — Phase 6

| Threat | Mitigation |
|--------|------------|
| Poisoned source comments | Untrusted graph/source blocks |
| Malicious node labels | Treated as data |
| Graph bomb | Max nodes/edges/bytes |
| Malformed graph | Defensive parser reject |
| Stale graph | GRAPH_STALE / stale=true |
| False inferred edge | Confidence labels; AMBIGUOUS filtered |
| Project-path escape | ProjectRegistry |
| Source-file escape | realpath containment |
| Symlink/junction | resolve + relative_to |
| Binary replacement | Pin path + version + hash metadata |
| CLI arg injection | Structured argv only |
| Env leak | Minimal env deny secrets |
| Partial write | candidate validate promote |
| Cache poisoning | Invalidate on hash change |
| ContextPack overexposure | Budgets |
| Graph-driven secrets | Secret scanner |
| Graphify MCP bypass | Not connected |
| Watch daemon | Disabled |
| Semantic / paid APIs | Forbidden |
