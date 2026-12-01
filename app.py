"""Single-command entry point for the offline StochasticTraffic web laboratory.

Usage:
    python app.py
    python app.py --host 127.0.0.1 --port 5050
"""

from __future__ import annotations

import argparse
from typing import Sequence

from web.app import create_app


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Launch the offline Nagel-Schreckenberg Traffic Simulation Laboratory."
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Local bind address (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=5000,
        help="Local TCP port (default: 5000).",
    )
    args = parser.parse_args(argv)

    app = create_app()
    print(f"StochasticTraffic Scientific Laboratory running offline at http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port, debug=False, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
