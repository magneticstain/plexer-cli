#!/usr/bin/env -S uv run
"""
Plexer - Normalize media files for use with Plex Media Server

Main App Entrypoint
"""

__author__ = "magneticstain"
__version__ = "1.0.2"
__license__ = "MIT"

import argparse
import sys

import logzero
from logzero import logger

# yes, docs suggest importing it twice:
# https://logzero.readthedocs.io/en/latest/#advanced-usage-examples
from plexer_cli.file_manager import FileManager


def fetch_cli_args() -> argparse.Namespace:
    """Parse CLI arguments passed to the application during startup"""

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "-v", "--verbose", action="count", default=0, help="Verbosity (-v, -vv, etc)"
    )

    parser.add_argument("--version", action="version", version=f"{__version__}")

    parser.add_argument("-s", "--source-dir", action="store", required=True)
    parser.add_argument("-d", "--destination-dir", action="store", required=True)

    parser.add_argument(
        "--prompt",
        choices=["all", "none", "default"],
        default="default",
        help="Behavior to take in regards to user prompts (e.g. correcting names for overwriting files). all = prompt user for every artifact; none = never prompt - just trust the heuristics; default = prompt for incomplete matches only",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Perform a trial run with no changes made",
    )

    return parser.parse_args()


def main():
    """Main entry point of the app"""

    cli_args = fetch_cli_args()

    # logzero.logfile(None)
    if cli_args.verbose == 1:
        logzero.loglevel(logzero.INFO)
    elif cli_args.verbose >= 2:
        logzero.loglevel(logzero.DEBUG)
    else:
        logzero.loglevel(logzero.WARNING)

    logger.info("starting Plexer")
    logger.debug("options: %s", cli_args)
    if cli_args.dry_run:
        logger.info("performing a dry run; NO CHANGES WILL BE MADE")

    fm = FileManager(src_dir=cli_args.source_dir, dst_dir=cli_args.destination_dir)

    logger.info("processing artifacts")
    result = fm.process_artifacts(
        artifacts=fm.get_artifacts(),
        prompt_behavior=cli_args.prompt,
        dry_run=cli_args.dry_run,
    )

    # the summary is the only output a non-verbose run produces, and it has to be visible: a refused
    # rename means media was deliberately skipped, and needs a human to sort out
    for line in result.summary():
        print(line)

    if not result.ok:
        logger.error("artifact processing completed with changes left unapplied")

        return 1

    logger.info("artifact processing completed successfully")

    return 0


if __name__ == "__main__":
    sys.exit(main())
