"""Run with `python -m generator [--out DIR]`."""
import argparse

from generator.generate import generate

parser = argparse.ArgumentParser(prog="generator", description="Write the synthetic nightly extracts.")
parser.add_argument("--out", default="data", help="output folder (default: data)")
print(f"wrote {generate(parser.parse_args().out)}")
