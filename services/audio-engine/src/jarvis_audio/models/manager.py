from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ALLOWED_MODELS = ("tiny", "base", "small")


class LocalWhisperModelManager:
    """Explicit local model manager. Never downloads unless install() is called."""

    def __init__(self, root: Path, *, allow_download: bool = True) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.allow_download = allow_download
        self._download_attempted_at_startup = False

    def list_models(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for name in ALLOWED_MODELS:
            manifest = self._manifest_path(name)
            if manifest.exists():
                items.append(json.loads(manifest.read_text(encoding="utf-8")))
            else:
                items.append({"name": name, "status": "missing", "verified": False})
        return items

    def model_path(self, name: str) -> Path:
        self._validate_name(name)
        return self.root / name

    def is_ready(self, name: str) -> bool:
        manifest = self._manifest_path(name)
        if not manifest.exists():
            return False
        data = json.loads(manifest.read_text(encoding="utf-8"))
        return bool(data.get("verified"))

    def install(self, name: str) -> dict[str, Any]:
        self._validate_name(name)
        if not self.allow_download:
            raise RuntimeError("MODEL_DOWNLOAD_DISABLED")
        target = self.model_path(name)
        target.mkdir(parents=True, exist_ok=True)
        # Download via faster-whisper snapshot only when explicitly installing.
        from faster_whisper.utils import download_model

        local = download_model(name, output_dir=str(target))
        local_path = Path(local)
        files = [p for p in local_path.rglob("*") if p.is_file()]
        hashes = {str(p.relative_to(local_path)): _sha256(p) for p in files}
        size = sum(p.stat().st_size for p in files)
        manifest = {
            "name": name,
            "source": "huggingface:Systran/faster-whisper-" + name,
            "installed_at": datetime.now(timezone.utc).isoformat(),
            "size_bytes": size,
            "files": hashes,
            "license": "MIT (faster-whisper / Whisper community weights)",
            "verified": False,
            "status": "installed",
            "path": str(local_path),
        }
        self._manifest_path(name).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return self.verify(name)

    def verify(self, name: str) -> dict[str, Any]:
        self._validate_name(name)
        manifest_path = self._manifest_path(name)
        if not manifest_path.exists():
            return {"name": name, "verified": False, "status": "missing"}
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        path = Path(data["path"])
        ok = path.exists()
        if ok:
            for rel, digest in data.get("files", {}).items():
                fp = path / rel
                if not fp.exists() or _sha256(fp) != digest:
                    ok = False
                    break
        data["verified"] = ok
        data["status"] = "verified" if ok else "tampered_or_incomplete"
        manifest_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return data

    def remove(self, name: str) -> None:
        self._validate_name(name)
        target = self.model_path(name)
        if target.exists():
            shutil.rmtree(target)
        mp = self._manifest_path(name)
        if mp.exists():
            mp.unlink()

    def _manifest_path(self, name: str) -> Path:
        return self.root / f"{name}.manifest.json"

    def _validate_name(self, name: str) -> None:
        if name not in ALLOWED_MODELS:
            raise ValueError(f"Unsupported model: {name}")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()
