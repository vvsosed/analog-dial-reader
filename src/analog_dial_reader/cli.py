"""Command-line interface: ``dial-reader calibrate`` and ``dial-reader run``."""

from __future__ import annotations

import argparse

from .config import DEFAULT_CONFIG_PATH


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dial-reader",
        description="Read an analog pressure gauge from a V4L2 camera.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    calibrate = sub.add_parser("calibrate", help="interactive one-time calibration")
    calibrate.add_argument("--config", default=str(DEFAULT_CONFIG_PATH),
                           help="where to write the calibration file")
    calibrate.add_argument("--device", type=int, default=2,
                           help="V4L2 device index (default 2 = /dev/video2)")

    run = sub.add_parser("run", help="live continuous reading")
    run.add_argument("--config", default=str(DEFAULT_CONFIG_PATH),
                     help="calibration file to load")

    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)

    if args.command == "calibrate":
        from .calibrate import run_calibration

        run_calibration(args.config, args.device)
    elif args.command == "run":
        from .app import run

        run(args.config)


if __name__ == "__main__":
    main()
