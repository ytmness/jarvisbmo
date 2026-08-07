# Graph Testing

## Default (offline)

```powershell
pytest
```

Uses `FakeCodeGraphBackend`. No network, no real Graphify.

## Real Graphify

Requires `scripts/install-graphify-runtime.ps1`.

```powershell
pytest -m graphify_real
```

## Security

`tests/security/test_phase6_graph_security.py` — no `graph.*` tools, no `shell=True`, query log disabled.
