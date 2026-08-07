# Windows Tool Policy

| Tool | Risk |
|------|------|
| window.list / window.active / ui.inspect / ui.find / audio.volume.get | L0 |
| window.focus / app.open / audio.volume.set | L1 |
| app.close_safe | L2 |
| ui.invoke/set_value/select/toggle | manifest (default L2, floor L1) |

Sin manifest → DENY. Cursor no fija riesgo.
