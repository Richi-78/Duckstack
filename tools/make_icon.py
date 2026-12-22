#!/usr/bin/env python3
"""Generate the DuckStack PNG icons in a freedesktop icon theme directory."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.icon import icon_png


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--sizes", type=int, nargs="+", default=[48, 64, 128, 256, 512])
    args = parser.parse_args()
    for size in args.sizes:
        path = args.out_dir / f"{size}x{size}" / "apps" / "duckstack.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(icon_png(size))
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
