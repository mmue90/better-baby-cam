"""Gemeinsamer Einstiegspunkt für noch nicht implementierte Dienste."""

import argparse
import sys
from importlib.metadata import version


def run_placeholder(service: str, argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=service)
    parser.add_argument(
        "--version", action="version", version=version("better-baby-cam-child")
    )
    parser.parse_args(argv)
    print(f"{service}: Dienst noch nicht implementiert.", file=sys.stderr)
    return 1
