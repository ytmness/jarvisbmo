# Arquitectura Windows Automation

```mermaid
flowchart TD
  Broker[ToolBroker] --> Service[WindowsControlService]
  Service --> Port[WindowsAutomationBackend]
  Port --> Fake[FakeWindowsBackend]
  Port --> Real[RealWindowsBackend]
  Real --> W32[pywin32]
  Real --> UIA[pywinauto uia]
  Real --> Audio[pycaw]
```

Jerarquía respetada: API específica → Win32/COM → UIA → (no app-adapter profundo) → **sin** input sintético ni visión.

Ciclo: ToolProposal → ToolRequest → Policy(+EffectiveRisk) → resolve → confirm → revalidate → execute → verify → ActionReceipt → ToolResult.
