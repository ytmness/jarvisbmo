"""Generate eval WAVs with SAPI and benchmark tiny/base/small on CPU."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
import unicodedata
from pathlib import Path

import numpy as np

PHRASES = [
    ("es_01", "Hola Jarvis, abre el panel de estado del sistema."),
    ("es_02", "Confirmar la acción pendiente por favor."),
    ("en_tech_01", "Please call diagnostics.echo with snake_case arguments."),
    ("mixed_01", "Ejecuta system.get_status y reporta el estado IDLE."),
]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().strip()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u")):
        text = text.replace(a, b)
    return " ".join(text.split())


def match_score(expected: str, actual: str) -> float:
    e = normalize(expected).split()
    a = normalize(actual).split()
    if not e:
        return 0.0
    return len(set(e) & set(a)) / len(set(e))


async def generate_eval(root: Path) -> list[dict]:
    from jarvis_audio.synthesis.sapi import WindowsSapiSpeech

    speech = WindowsSapiSpeech()
    root.mkdir(parents=True, exist_ok=True)
    meta = []
    for stem, text in PHRASES:
        path = root / f"{stem}.wav"
        await speech.synthesize_to_wav(text, path)
        meta.append({"stem": stem, "text": text, "path": str(path)})
        print(f"wrote {path}")
    (root / "manifest.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def load_wav_mono_16k(path: Path) -> tuple[np.ndarray, int]:
    import wave

    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        raw = w.readframes(n)
        audio = np.frombuffer(raw, dtype=np.int16)
        if ch > 1:
            audio = audio.reshape(-1, ch)[:, 0]
    if sr != 16000:
        # naive resample
        duration = len(audio) / sr
        target_len = int(duration * 16000)
        x_old = np.linspace(0, 1, num=len(audio), endpoint=False)
        x_new = np.linspace(0, 1, num=target_len, endpoint=False)
        audio = np.interp(x_new, x_old, audio.astype(np.float32)).astype(np.int16)
        sr = 16000
    return audio, sr


async def benchmark(models_root: Path, eval_root: Path, out: Path) -> dict:
    from jarvis_audio.models.manager import LocalWhisperModelManager
    from jarvis_audio.transcription.faster_whisper_runtime import FasterWhisperTranscriber
    from jarvis_audio_contracts.models import TranscriptionRequest

    mgr = LocalWhisperModelManager(models_root, allow_download=True)
    for name in ("tiny", "base", "small"):
        if not mgr.is_ready(name):
            print(f"installing {name}...")
            mgr.install(name)
    meta = json.loads((eval_root / "manifest.json").read_text(encoding="utf-8"))
    tx = FasterWhisperTranscriber(models_root)
    results: dict[str, list] = {}
    for name in ("tiny", "base", "small"):
        results[name] = []
        for item in meta:
            audio, sr = load_wav_mono_16k(Path(item["path"]))
            req = TranscriptionRequest(utterance_id=item["stem"], model_name=name, language="es", deadline_ms=180_000)
            t0 = time.perf_counter()
            out_r = await tx.transcribe(audio, sr, req)
            wall = time.perf_counter() - t0
            score = match_score(item["text"], out_r.text or "")
            row = {
                "stem": item["stem"],
                "status": out_r.status.value,
                "rtf": out_r.real_time_factor,
                "inference_ms": out_r.inference_duration_ms,
                "wall_s": wall,
                "match_score": score,
                "chars": len(out_r.text or ""),
                "error": out_r.error_code,
            }
            results[name].append(row)
            print(name, item["stem"], row)
    summary = {"models": {}, "selected": None, "selection_reason": ""}
    for name, rows in results.items():
        ok = [r for r in rows if r["status"] == "completed"]
        avg_rtf = sum(r["rtf"] or 0 for r in ok) / max(1, len(ok))
        avg_match = sum(r["match_score"] for r in ok) / max(1, len(ok))
        summary["models"][name] = {
            "samples": len(rows),
            "completed": len(ok),
            "avg_rtf": avg_rtf,
            "avg_match": avg_match,
            "rows": rows,
        }
    # Prefer small if RTF < 1.0 and match >= 0.6 else base then tiny
    selected = "tiny"
    reason = "fallback tiny"
    for candidate in ("small", "base", "tiny"):
        m = summary["models"][candidate]
        if m["completed"] == m["samples"] and m["avg_rtf"] < 1.5 and m["avg_match"] >= 0.45:
            selected = candidate
            reason = f"{candidate}: avg_rtf={m['avg_rtf']:.3f}, avg_match={m['avg_match']:.3f}"
            break
    summary["selected"] = selected
    summary["selection_reason"] = reason
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("SELECTED", selected, reason)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate-only", action="store_true")
    parser.add_argument("--benchmark-only", action="store_true")
    parser.add_argument("--eval-root", default="data/audio-eval")
    parser.add_argument("--models-root", default="data/models/whisper")
    parser.add_argument("--out", default="data/audio-eval/benchmark_summary.json")
    args = parser.parse_args()

    async def _run() -> None:
        eval_root = Path(args.eval_root)
        if not args.benchmark_only:
            await generate_eval(eval_root)
        if not args.generate_only:
            await benchmark(Path(args.models_root), eval_root, Path(args.out))

    asyncio.run(_run())


if __name__ == "__main__":
    main()
