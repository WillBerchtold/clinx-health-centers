"""Commands of the ``funding`` part. ``register`` adds them to the program's command line."""

from __future__ import annotations

import argparse


def register(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add this part's commands. Each sets ``run`` to a function taking the parsed arguments."""
