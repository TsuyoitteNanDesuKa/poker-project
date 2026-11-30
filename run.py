"""Texas Hold'em gelistirme sunucusunu acar.

Kullanim:
    python run.py            # http://127.0.0.1:8000
    python run.py --port 9000
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Kurulum yapilmadan (pip install -e .) da calisabilsin diye src/ yola eklenir.
SRC = Path(__file__).parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import uvicorn  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Poker egitim uygulamasi")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    parser.add_argument(
        "--no-warmup",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args()

    uvicorn.run("poker.api.app:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
