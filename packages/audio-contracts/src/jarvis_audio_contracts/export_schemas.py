from __future__ import annotations

from pathlib import Path

from jarvis_audio_contracts.models import (
    AudioCaptureConfig,
    AudioDevice,
    SpeechRequest,
    SpeechResult,
    TranscriptionRequest,
    TranscriptionResult,
)


def export_schemas(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    models = {
        "AudioDevice": AudioDevice,
        "AudioCaptureConfig": AudioCaptureConfig,
        "TranscriptionRequest": TranscriptionRequest,
        "TranscriptionResult": TranscriptionResult,
        "SpeechRequest": SpeechRequest,
        "SpeechResult": SpeechResult,
    }
    for name, model in models.items():
        (out_dir / f"{name}.schema.json").write_text(
            model.model_json_schema().__str__() if False else __import__("json").dumps(model.model_json_schema(), indent=2),
            encoding="utf-8",
        )


if __name__ == "__main__":
    export_schemas(Path(__file__).resolve().parents[1] / "schemas")
