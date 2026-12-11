"""Command line entry point. Commands are declared now and implemented in later blocks."""

import argparse

COMMANDS = {
    "generate": "write the synthetic nightly extracts",
    "check": "load one extract and run the data checks",
    "build": "build the candidate page",
    "publish": "publish the candidate page if every check passes",
    "nightly": "load, check, build and publish or block",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="customer360",
        description="Build a one-file customer 360 page and publish it only if the data passes its checks.",
    )
    sub = parser.add_subparsers(dest="command", metavar="command")
    for name, help_text in COMMANDS.items():
        sub.add_parser(name, help=help_text)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    print(f"'{args.command}' is not implemented yet.")
    return 2
