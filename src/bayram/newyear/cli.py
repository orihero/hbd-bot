"""``python -m bayram.newyear.cli build|render`` — build masters once, render names on demand."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from bayram.newyear.photo import PhotoRefused
from bayram.newyear.render import NameRefused, build_master, render


def _root(value: str | None) -> Path:
    return Path(value or os.environ.get("BAYRAM_NEWYEAR_ROOT", "var/newyear"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bayram.newyear.cli")
    parser.add_argument("--root")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build the static segments + audio of a template")
    b.add_argument("template")
    r = sub.add_parser("render", help="render one or more names")
    r.add_argument("template")
    r.add_argument("--lang", default="uz")
    r.add_argument("--out", default="var/newyear/out")
    r.add_argument("--photo", type=Path, help="the recipient's photo (optional)")
    r.add_argument("names", nargs="+")
    args = parser.parse_args(argv)
    root = _root(args.root)

    if args.command == "build":
        started = time.perf_counter()
        for path in build_master(root, args.template):
            print(path)
        print(f"built in {time.perf_counter() - started:.1f}s")
        return 0

    status = 0
    for name in args.names:
        started = time.perf_counter()
        safe = "".join(c if c.isalnum() else "_" for c in name)
        tag = "-photo" if args.photo else ""
        out = Path(args.out) / f"{args.template}-{args.lang}-{safe}{tag}.mp4"
        try:
            done = render(root, args.template, args.lang, name, out, photo=args.photo)
        except (NameRefused, PhotoRefused) as refused:
            print(f"REFUSED {name!r}: {refused.reason}")
            status = 1
            continue
        print(f"{done.display!r} -> {out} in {time.perf_counter() - started:.2f}s")
    return status


if __name__ == "__main__":
    sys.exit(main())
