# Windows Testing

## Default

`JARVIS_WINDOWS_MODE=fake` — FakeWindowsAutomationBackend. Marker `windows_real` deseleccionado.

## Real

```powershell
$env:JARVIS_WINDOWS_MODE="real"
pytest -m windows_real
```

Siempre restaurar volumen. Cerrar Calculator/Notepad.

## Spike

```powershell
.\.venv\Scripts\python.exe scripts\windows_spike.py
```

## winapp CLI

Evaluación opcional como inspector preview; **no** es dependencia runtime ni tool jarvis. Si se usa, comparar AutomationIds/árboles vs pywinauto y documentar diferencias aquí.

## Baseline

Medir (no optimizar aún): enum ventanas, inspect, launch, focus, verify, roundtrip voz→acción.
