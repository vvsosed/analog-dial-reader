"""Command-line interface: ``calibrate``, ``run``, and ``serve`` subcommands."""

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

    serve = sub.add_parser("serve", help="headless backend + web UI")
    serve.add_argument("--config", default=str(DEFAULT_CONFIG_PATH),
                       help="calibration file to load/save")
    serve.add_argument("--device", type=int, default=None,
                       help="override the V4L2 device index from the config")
    serve.add_argument("--host", default="127.0.0.1",
                       help="address to bind (default 127.0.0.1)")
    serve.add_argument("--port", type=int, default=8000,
                       help="port to bind (default 8000)")

    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)

    if args.command == "calibrate":
        from .calibrate import run_calibration

        run_calibration(args.config, args.device)
    elif args.command == "run":
        from .app import run

        run(args.config)
    elif args.command == "serve":
        from .server.runner import serve

        serve(
            config=args.config,
            host=args.host,
            port=args.port,
            device=args.device,
        )


if __name__ == "__main__":
    main()
