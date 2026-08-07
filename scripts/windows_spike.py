"""Phase 4 stack spike — real Windows only. Run: python scripts/windows_spike.py"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "windows-contracts" / "src"))
sys.path.insert(0, str(ROOT / "integrations" / "windows" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "contracts" / "src"))


async def main() -> int:
    from jarvis_windows import build_windows_stack
    from jarvis_windows_contracts.models import UISelector

    registry, _manifests, backend = build_windows_stack(ROOT, mode="real")
    calc = registry.get("calculator")
    assert calc is not None, "calculator not registered"

    print("1. open calculator")
    win = await backend.open_application(calc)
    print("   window", win.window_id, win.hwnd, win.pid, win.process_name)

    print("2. revalidate hwnd/pid")
    win = await backend.revalidate_window(win)
    print("   ok", win.foreground)

    print("3/4. inspect UIA tree")
    nodes = await backend.inspect_ui(win, max_depth=4, max_nodes=100)
    print("   nodes", len(nodes))
    sample = [n for n in nodes if n.automation_id][:5]
    for n in sample:
        print("   -", n.automation_id, n.control_type, n.name)

    print("5. find num7Button")
    try:
        el = await backend.find_ui(win, UISelector(automation_id="num7Button", control_type="Button"))
        print("   found", el.element_id, el.supported_patterns)
        print("6. invoke")
        print("  ", await backend.invoke_ui(win, el))
    except Exception as exc:
        print("   find/invoke skipped:", type(exc).__name__, exc)

    print("7-10. volume")
    before = await backend.get_volume()
    print("   before", before)
    mid = max(0, min(100, before.level - 1 if before.level > 0 else before.level + 1))
    after = await backend.set_volume(mid)
    print("   set", after)
    restored = await backend.set_volume(before.level)
    print("   restored", restored)

    print("11. close")
    print("  ", await backend.close_window_safe(win))
    print("SPIKE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
