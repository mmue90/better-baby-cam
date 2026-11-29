"""Einstiegspunkt des Steuerungsprozesses."""

from babycam.common.cli import run_placeholder


def main(argv: list[str] | None = None) -> int:
    return run_placeholder("babycam-core", argv)


if __name__ == "__main__":
    raise SystemExit(main())
