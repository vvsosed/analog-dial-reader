"""Command-line interface: ``calibrate``, ``run``, and ``serve`` subcommands."""

from __future__ import annotations

import argparse

from .config import DEFAULT_CONFIG_PATH, ConfigError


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
    serve.add_argument("--mqtt-host", default="localhost",
                       help="MQTT broker host (default localhost)")
    serve.add_argument("--mqtt-port", type=int, default=1883,
                       help="MQTT broker port (default 1883)")
    serve.add_argument("--mqtt-topic", default="vacuum-pump/dial-reader/reading",
                       help="MQTT publish topic (default vacuum-pump/dial-reader/reading)")
    serve.add_argument("--mqtt-interval", type=float, default=1.0,
                       help="seconds between MQTT publishes (default 1.0)")
    serve.add_argument("--no-mqtt", dest="mqtt_enabled", action="store_false",
                       default=True, help="disable MQTT publishing")

    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)

    # Imported here, like the commands themselves, so build_parser() stays
    # free of OpenCV.
    from .camera import CameraError

    # A missing camera or an unusable calibration is something the user can
    # fix, so it gets one line on stderr and a failing exit status rather
    # than a traceback.
    try:
        _dispatch(args)
    except (ConfigError, CameraError) as exc:
        raise SystemExit(f"error: {exc}") from None


def _dispatch(args: argparse.Namespace) -> None:
    if args.command == "calibrate":
        from .calibrate import run_calibration

        run_calibration(args.config, args.device)
    elif args.command == "run":
        from .app import run

        try:
            run(args.config)
        except FileNotFoundError:
            raise SystemExit(
                f"error: no calibration file at {args.config} "
                "(create one with `dial-reader calibrate` or `dial-reader serve`)"
            ) from None
    elif args.command == "serve":
        from .server.runner import serve

        serve(
            config=args.config,
            host=args.host,
            port=args.port,
            device=args.device,
            mqtt_enabled=args.mqtt_enabled,
            mqtt_host=args.mqtt_host,
            mqtt_port=args.mqtt_port,
            mqtt_topic=args.mqtt_topic,
            mqtt_interval=args.mqtt_interval,
        )


if __name__ == "__main__":
    main()
