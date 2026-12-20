"""``hermes debug`` subcommand parser."""

from __future__ import annotations

import argparse
from typing import Callable

from hermes_cli.product_identity import cli_cmd, product_name


def build_debug_parser(subparsers, *, cmd_debug: Callable) -> None:
    """Attach the ``debug`` subcommand to ``subparsers``."""
    debug_parser = subparsers.add_parser(
        "debug", help="Debug tools — upload logs and system info for support",
        description=f"Debug utilities for {product_name()}. Use '{cli_cmd()} debug share' to "
        "upload an allowlisted debug summary (versions, config key names, error "
        "counts; no log text) to a public paste, or "
        f"'{cli_cmd()} debug share --nous' to send full redacted logs to private Nous storage.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""\
Examples:
    {cli_cmd()} debug share              Upload debug report (asks for confirmation)
    {cli_cmd()} debug share --yes        Skip confirmation (for scripts/CI)
    {cli_cmd()} debug share --lines 500  Scan/include more log lines
    {cli_cmd()} debug share --expire 30  Keep dpaste.com fallback pastes for 30 days
    {cli_cmd()} debug share --local      Print report locally (no upload)
    {cli_cmd()} debug share --nous --no-redact  Send unredacted logs to Nous storage
    {cli_cmd()} debug share --nous       Upload to Nous-internal storage (private)
    {cli_cmd()} debug delete <url>       Delete a previously uploaded paste
""")
    debug_sub = debug_parser.add_subparsers(dest="debug_command")
    share_parser = debug_sub.add_parser(
        "share", help="Upload an allowlisted debug summary to a public paste (full logs: --nous)")
    share_parser.add_argument(
        "--lines", type=int, default=200,
        help="Log lines per file: scanned for the public summary's error counts, "
            "included verbatim (redacted) with --nous / --local (default: 200)")
    share_parser.add_argument(
        "--expire", type=int, default=1,
        help="dpaste.com fallback retention in days (minimum 1; default: 1). "
            "paste.rs pastes are always deleted after 6 hours, but if the "
            "upload falls back to dpaste.com the pastes live for this many "
            "days and cannot be deleted.")
    share_parser.add_argument(
        "--local", action="store_true", help="Print the report locally instead of uploading")
    share_parser.add_argument(
        "-y", "--yes", action="store_true",
        help="Skip the confirmation prompt and upload immediately. Required "
            "in non-interactive contexts (scripts/CI); without it, and with "
            "no TTY on stdin, the command refuses rather than upload silently.")
    share_parser.add_argument(
        "--no-redact", action="store_true",
        help="Disable secret redaction of the logs sent with --nous or printed "
            "with --local (default: redact). The public paste never carries log "
            "text, so this flag cannot put logs there.")
    share_parser.add_argument(
        "--nous", action="store_true",
        help="Upload the debug bundle to Nous-internal storage (AWS S3) instead "
            "of a public paste service. The bundle is private — viewable only "
            "by Nous staff (and allowlisted Discord mods) via a Google-login-"
            "gated viewer — and auto-deletes after 14 days. Still force-redacts "
            "secrets unless --no-redact is also passed.")
    delete_parser = debug_sub.add_parser(
        "delete", help=f"Delete a paste uploaded by '{cli_cmd()} debug share'")
    delete_parser.add_argument(
        "urls", nargs="*", default=[],
        help="One or more paste URLs to delete (e.g. https://paste.rs/abc123)")
    debug_parser.set_defaults(func=cmd_debug)
