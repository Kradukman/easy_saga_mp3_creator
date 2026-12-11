"""Allows `python -m easy_saga`: starts the app."""

from easy_saga.app import main

if __name__ == "__main__":  # not when a linking process (multiprocessing "spawn") imports this module again
    raise SystemExit(main())
