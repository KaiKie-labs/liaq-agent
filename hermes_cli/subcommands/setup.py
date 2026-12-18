"""``hermes setup`` subcommand parser."""

from __future__ import annotations

from typing import Callable

from hermes_cli.product_identity import cli_cmd, is_liaq, product_name


def build_setup_parser(subparsers, *, cmd_setup: Callable) -> None:
    """Attach the ``setup`` subcommand to ``subparsers``."""
    _is_liaq = is_liaq()
    _prog = cli_cmd()
    _product = product_name()
    setup_parser = subparsers.add_parser(
        "setup", help="Interactive setup wizard",
        description=f"Configure {_product} with an interactive wizard. "
        f"Run a specific section: "
        f"{_prog} setup model|tts|terminal|gateway|tools|telemetry|agent")
    setup_parser.add_argument(
        "section", nargs="?",
        choices=["model", "tts", "terminal", "gateway", "tools", "telemetry", "agent"],
        default=None, help="Run a specific setup section instead of the full wizard")
    setup_parser.add_argument(
        "--non-interactive", action="store_true",
        help="Non-interactive mode (use defaults/env vars)")
    setup_parser.add_argument(
        "--reset", action="store_true", help="Reset configuration to defaults")
    setup_parser.add_argument(
        "--reconfigure", action="store_true",
        help=f"(Default on existing installs.) Re-run the full wizard, "
        f"showing current values as defaults. Kept for backwards "
        f"compatibility — a bare '{_prog} setup' now does this.")
    setup_parser.add_argument(
        "--quick", action="store_true",
        help="On existing installs: only prompt for items that are missing "
        "or unset, instead of running the full reconfigure wizard.")
    setup_parser.add_argument(
        "--portal", action="store_true",
        help="One-shot Nous Portal setup: log in via OAuth, pick a Nous "
        "model, set Nous as the inference provider, and opt into the Tool "
        "Gateway. Skips the rest of the wizard.")
    setup_parser.set_defaults(func=cmd_setup)
