import json
from pathlib import Path

g = json.loads(Path("graphify-out/graph.json").read_text(encoding="utf-8"))
nodes = g.get("nodes", [])
edges = g.get("links", [])
print("nodes", len(nodes), "edges", len(edges))
id_to = {}
for n in nodes:
    label = n.get("label") or n.get("name") or n.get("id")
    src = n.get("source") or n.get("file") or n.get("path") or ""
    id_to[n.get("id", label)] = (str(label), str(src))

forbidden = []
for e in edges:
    src = e.get("source") or e.get("from")
    dst = e.get("target") or e.get("to")
    rel = e.get("relation") or e.get("type") or e.get("label")
    s = id_to.get(src, (str(src), ""))
    d = id_to.get(dst, (str(dst), ""))
    sblob = (s[0] + " " + s[1]).lower().replace("\\", "/")
    dblob = (d[0] + " " + d[1]).lower().replace("\\", "/")
    if "cursor-adapter" in sblob and any(
        x in dblob for x in ["pywinauto", "pycaw", "comtypes", "win32gui", "win32api"]
    ):
        forbidden.append((s, d, rel))
    if "services/jarvis-core" in sblob and any(
        x in dblob for x in ["pywinauto", "pycaw", "comtypes", "win32gui", "win32api"]
    ):
        forbidden.append((s, d, rel))

print("forbidden_count", len(forbidden))
for item in forbidden[:20]:
    print("FORBIDDEN", item)
assert len(forbidden) == 0
print("scan_ok")
