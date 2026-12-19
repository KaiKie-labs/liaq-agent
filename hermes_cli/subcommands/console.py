"""``{cli_cmd} console`` subcommand parser."""

from __future__ import annotations

from typing import Callable

from hermes_cli.product_identity import cli_cmd, product_name


def build_console_parser(subparsers, *, cmd_console: Callable) -> None:
    """Attach the safe Liaq Console REPL subcommand."""
    console_parser = subparsers.add_parser(
        "console", help=f"Open the safe {product_name()} command console",
        description=f"Open a curated {product_name()} command REPL. This is not a raw shell and "
            f"does not expose the full {cli_cmd()} CLI.")
    console_parser.set_defaults(func=cmd_console)
