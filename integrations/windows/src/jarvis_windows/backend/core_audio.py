from __future__ import annotations

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import VolumeState


class BackendError(Exception):
    def __init__(self, code: WindowsErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class WindowsCoreAudioAdapter:
    """Master volume via pycaw / Core Audio. No per-app sessions exposed."""

    def get(self) -> VolumeState:
        volume = self._endpoint()
        level = int(round(float(volume.GetMasterVolumeLevelScalar()) * 100))
        muted = bool(volume.GetMute())
        return VolumeState(level=max(0, min(100, level)), muted=muted)

    def set(self, level: int, muted: bool | None = None) -> VolumeState:
        volume = self._endpoint()
        level = max(0, min(100, int(level)))
        volume.SetMasterVolumeLevelScalar(level / 100.0, None)
        if muted is not None:
            volume.SetMute(1 if muted else 0, None)
        return self.get()

    def _endpoint(self):
        try:
            from pycaw.pycaw import AudioUtilities
        except Exception as exc:
            raise BackendError(WindowsErrorCode.INTERNAL_ERROR, f"pycaw unavailable: {exc}") from exc
        try:
            device = AudioUtilities.GetSpeakers()
            volume = getattr(device, "EndpointVolume", None)
            if volume is None:
                raise BackendError(WindowsErrorCode.INTERNAL_ERROR, "EndpointVolume missing")
            return volume
        except BackendError:
            raise
        except Exception as exc:
            raise BackendError(WindowsErrorCode.INTERNAL_ERROR, str(exc)) from exc
