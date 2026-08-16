from __future__ import annotations

import argparse

import uvicorn

from jarvis_core.api import assert_loopback_host, create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Jarvis Core local API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8741)
    args = parser.parse_args()
    from jarvis_contracts.dotenv import load_local_dotenv

    load_local_dotenv()
    assert_loopback_host(args.host)
    app = create_app()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
