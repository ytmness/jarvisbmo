# Phase 9 WGC Spike Result

**Date:** 2026-08-08
**Status:** WGC AVAILABLE (via LearningModelDevice device source)

## Packages retained

| Package | Version | Needed |
|---------|---------|--------|
| `winrt-runtime` | 3.2.1 | Yes |
| `winrt-Windows.Graphics.Capture` | 3.2.1 | Yes |
| `winrt-Windows.Graphics.Capture.Interop` | 3.2.1 | Yes |
| `winrt-Windows.Graphics.DirectX` | 3.2.1 | Yes |
| `winrt-Windows.Graphics.DirectX.Direct3D11` | 3.2.1 | Yes |
| `winrt-Windows.Graphics.Imaging` | 3.2.1 | Yes |
| `winrt-Windows.Graphics` | 3.2.1 | Yes |
| `winrt-Windows.Storage.Streams` | 3.2.1 | Yes |
| `winrt-Windows.Foundation` | 3.2.1 | Yes (events) |
| `winrt-Windows.Foundation.Collections` | 3.2.1 | Yes |
| `winrt-Windows.AI.MachineLearning` | 3.2.1 | Yes (IDirect3DDevice source) |

## Findings

1. `create_for_window(hwnd)` works.
2. `Direct3D11CaptureFramePool.create_free_threaded` works when given a real PyWinRT `IDirect3DDevice`.
3. Frame arrive → `SoftwareBitmap.create_copy_from_surface_async` → `BitmapEncoder` PNG works.
4. Spike capture of Notepad: 910×748, ~27 KB PNG, non-empty.

### D3D11InteropBridge (ctypes)

`D3D11CreateDevice` → `QueryInterface(IDXGIDevice)` → `CreateDirect3D11DeviceFromDXGIDevice` succeeds (HRESULT 0).

Wrapping the resulting `IInspectable*` into PyWinRT `IDirect3DDevice` fails: `IDirect3DDevice._from(ptr)` raises `TypeError: not a System.Object`. PyWinRT has no public `from_abi` for raw COM pointers (known limitation; see pywinrt/python-winsdk#11).

Per ADR: ctypes expansion stops here. Prefer WinRT-native device acquisition.

### Device source used in production WGC backend

```text
LearningModelDevice(DIRECTX_HIGH_PERFORMANCE).direct3d11_device
```

This returns a proper PyWinRT `IDirect3DDevice` without ctypes wrap. Documented as the practical device source for Phase 9; not an alternate vision AI.

## Decision

```text
primary backend = WindowsGraphicsCaptureBackend (AVAILABLE)
device_source   = LearningModelDevice
fallback        = Win32PrintWindowCaptureBackend (degraded)
wgc_real        = runnable
```
