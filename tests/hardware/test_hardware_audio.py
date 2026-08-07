"""Hardware-marked suite — excluded by default (pytest -m 'not hardware')."""

from __future__ import annotations

import pytest


@pytest.mark.hardware
def test_list_real_devices() -> None:
    from jarvis_audio.devices.sounddevice_devices import SoundDeviceEnumerator

    devices = SoundDeviceEnumerator().list_devices()
    assert isinstance(devices, list)


@pytest.mark.hardware
def test_list_sapi_voices() -> None:
    from jarvis_audio.synthesis.sapi import WindowsSapiSpeech

    voices = WindowsSapiSpeech().list_voices()
    assert any("Sabina" in v["name"] for v in voices)
