#!/usr/bin/env python3
"""Opt-in local preview of stored synthetic machine histories."""

from threading import Event

from dashboard_server import fixture_dashboard


def main():
    with fixture_dashboard() as port:
        print(f"Synthetic machine comparison: http://127.0.0.1:{port}/", flush=True)
        try:
            Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
