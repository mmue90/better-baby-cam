"""Lokale Steuerung über Unix-Socket."""
import argparse
import socket


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", default="/run/babycam/control.sock")
    parser.add_argument("command", nargs="+")
    args = parser.parse_args()
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(4)
        client.connect(args.socket)
        client.sendall((" ".join(args.command)+"\n").encode())
        with client.makefile("r") as stream:
            response = stream.readline(4096).strip()
    print(response)
    if response == "ERROR" or not response:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
