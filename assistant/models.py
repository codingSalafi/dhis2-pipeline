"""List the models your key can use. Example: ./assistant.sh models --provider kimi"""
import argparse
import sys

from .providers import PROVIDERS, list_models

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--provider", choices=list(PROVIDERS), required=True)
args = p.parse_args()
try:
    print("\n".join(list_models(args.provider)))
except ValueError as exc:
    sys.exit(str(exc))
