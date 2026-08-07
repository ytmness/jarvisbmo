from __future__ import annotations

"""Install Whisper models explicitly (never called at daemon startup)."""

import argparse
from pathlib import Path

from jarvis_audio.models.manager import LocalWhisperModelManager


def main() -> None:
    parser = argparse.ArgumentParser(description="Install/verify local Whisper models")
    parser.add_argument("action", choices=["list", "install", "verify", "remove"])
    parser.add_argument("name", nargs="?", default=None)
    parser.add_argument("--root", default="data/models/whisper")
    args = parser.parse_args()
    mgr = LocalWhisperModelManager(Path(args.root), allow_download=True)
    if args.action == "list":
        for item in mgr.list_models():
            print(item)
    elif args.action == "install":
        assert args.name
        print(mgr.install(args.name))
    elif args.action == "verify":
        assert args.name
        print(mgr.verify(args.name))
    elif args.action == "remove":
        assert args.name
        mgr.remove(args.name)
        print({"removed": args.name})


if __name__ == "__main__":
    main()
