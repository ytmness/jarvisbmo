"""Minimal D3D11 interop for Windows.Graphics.Capture.

Responsibilities only:
  D3D11CreateDevice -> IDXGIDevice -> CreateDirect3D11DeviceFromDXGIDevice -> IDirect3DDevice

No generic DirectX surface. Core never imports this module.
"""

from __future__ import annotations

import ctypes
from ctypes import HRESULT, POINTER, byref, c_void_p, c_uint32, c_ulong
from typing import Any


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(data1: int, data2: int, data3: int, data4: bytes) -> GUID:
    g = GUID()
    g.Data1 = data1
    g.Data2 = data2
    g.Data3 = data3
    for i, b in enumerate(data4):
        g.Data4[i] = b
    return g


# {54ec77fa-1377-44e6-8c32-88fd5f44c84c}
IID_IDXGIDevice = _guid(
    0x54EC77FA, 0x1377, 0x44E6, bytes([0x8C, 0x32, 0x88, 0xFD, 0x5F, 0x44, 0xC8, 0x4C])
)

D3D_DRIVER_TYPE_HARDWARE = 1
D3D11_SDK_VERSION = 7
D3D11_CREATE_DEVICE_BGRA_SUPPORT = 0x20
D3D11_CREATE_DEVICE_SINGLETHREADED = 0x1


class _IUnknownVtbl(ctypes.Structure):
    _fields_ = [
        (
            "QueryInterface",
            ctypes.WINFUNCTYPE(
                HRESULT, c_void_p, POINTER(GUID), POINTER(c_void_p)
            ),
        ),
        ("AddRef", ctypes.WINFUNCTYPE(c_ulong, c_void_p)),
        ("Release", ctypes.WINFUNCTYPE(c_ulong, c_void_p)),
    ]


class _IUnknown(ctypes.Structure):
    _fields_ = [("lpVtbl", POINTER(_IUnknownVtbl))]


class D3D11InteropBridge:
    """Creates a WinRT IDirect3DDevice usable by Direct3D11CaptureFramePool."""

    def __init__(self) -> None:
        self._d3d11 = ctypes.WinDLL("d3d11.dll")
        self._device_ptr: c_void_p | None = None
        self._context_ptr: c_void_p | None = None
        self._dxgi_ptr: c_void_p | None = None
        self._winrt_ptr: c_void_p | None = None
        self._winrt_device: Any = None

    @property
    def device(self) -> Any:
        if self._winrt_device is None:
            raise RuntimeError("D3D11 device not created")
        return self._winrt_device

    def create_device(self) -> Any:
        from winrt.windows.graphics.directx.direct3d11 import IDirect3DDevice

        create = self._d3d11.D3D11CreateDevice
        create.argtypes = [
            c_void_p,
            c_uint32,
            c_void_p,
            c_uint32,
            c_void_p,
            c_uint32,
            c_uint32,
            POINTER(c_void_p),
            POINTER(c_uint32),
            POINTER(c_void_p),
        ]
        create.restype = HRESULT

        device = c_void_p()
        context = c_void_p()
        feature_level = c_uint32()
        hr = create(
            None,
            D3D_DRIVER_TYPE_HARDWARE,
            None,
            D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            None,
            0,
            D3D11_SDK_VERSION,
            byref(device),
            byref(feature_level),
            byref(context),
        )
        if hr != 0 or not device.value:
            raise OSError(f"D3D11CreateDevice failed: HRESULT=0x{hr & 0xFFFFFFFF:08X}")

        self._device_ptr = device
        self._context_ptr = context

        # QueryInterface IDXGIDevice
        unk = ctypes.cast(device, POINTER(_IUnknown)).contents
        dxgi = c_void_p()
        hr = unk.lpVtbl.contents.QueryInterface(
            device, byref(IID_IDXGIDevice), byref(dxgi)
        )
        if hr != 0 or not dxgi.value:
            raise OSError(
                f"QueryInterface(IDXGIDevice) failed: HRESULT=0x{hr & 0xFFFFFFFF:08X}"
            )
        self._dxgi_ptr = dxgi

        create_winrt = self._d3d11.CreateDirect3D11DeviceFromDXGIDevice
        create_winrt.argtypes = [c_void_p, POINTER(c_void_p)]
        create_winrt.restype = HRESULT
        winrt_inspectable = c_void_p()
        hr = create_winrt(dxgi, byref(winrt_inspectable))
        if hr != 0 or not winrt_inspectable.value:
            raise OSError(
                "CreateDirect3D11DeviceFromDXGIDevice failed: "
                f"HRESULT=0x{hr & 0xFFFFFFFF:08X}"
            )
        self._winrt_ptr = winrt_inspectable

        # Transfer ownership into PyWinRT wrapper
        self._winrt_device = IDirect3DDevice._from(winrt_inspectable.value)
        # Prevent double-free of the raw pointer we handed off
        self._winrt_ptr = None
        return self._winrt_device

    def close(self) -> None:
        def _release(ptr: c_void_p | None) -> None:
            if ptr is None or not ptr.value:
                return
            unk = ctypes.cast(ptr, POINTER(_IUnknown)).contents
            unk.lpVtbl.contents.Release(ptr)

        if self._winrt_device is not None:
            try:
                self._winrt_device.close()
            except Exception:
                pass
            self._winrt_device = None
        _release(self._winrt_ptr)
        self._winrt_ptr = None
        _release(self._dxgi_ptr)
        self._dxgi_ptr = None
        _release(self._context_ptr)
        self._context_ptr = None
        _release(self._device_ptr)
        self._device_ptr = None

    def __enter__(self) -> D3D11InteropBridge:
        self.create_device()
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
