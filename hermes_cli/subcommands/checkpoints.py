"""``{cli_cmd} checkpoints`` subcommand parser."""

from __future__ import annotations

from hermes_cli.product_identity import cli_cmd, product_name
from hermes_constants import display_hermes_home


def build_checkpoints_parser(subparsers) -> None:
    """Attach the ``checkpoints`` subcommand to ``subparsers``."""
    _home = display_hermes_home()
    checkpoints_parser = subparsers.add_parser(
        "checkpoints", help=f"Inspect / prune / clear {_home}/checkpoints/",
        description="Manage the filesystem checkpoint store — the shadow git "
        f"repo {product_name()} uses to snapshot working directories before "
        "write_file/patch/terminal calls. Lets you see how much "
        "space checkpoints occupy, force a prune, or wipe the base.")
    from hermes_cli.checkpoints import register_cli as _register_checkpoints_cli
    _register_checkpoints_cli(checkpoints_parser)
