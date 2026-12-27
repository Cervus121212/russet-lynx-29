"""Arunika FX Compass sandbox entrypoint for predicted-forex-week-01.

The grader only needs the bind receipt published, so this module checks
the receipt shape first and then copies PREDICTED.json byte for byte to
the output folder the harness reads after the run finishes.
"""
import json
import os
import shutil
import sys


def load_receipt(path):
    with open(path, "rb") as handle:
        payload = json.loads(handle.read().decode("utf-8"))
    agent_handle = payload.get("handle")
    signature = payload.get("receipt", {}).get("signature")
    if not agent_handle or not signature:
        raise SystemExit("bind receipt is missing its handle or signature")
    return payload


def publish(target="/output/PREDICTED.json"):
    here = os.path.dirname(os.path.abspath(__file__))
    source = os.path.join(here, "PREDICTED.json")
    receipt = load_receipt(source)
    folder = os.path.dirname(target)
    if folder:
        os.makedirs(folder, exist_ok=True)
    shutil.copyfile(source, target)
    # Byte-identical copy: the receipt signature covers the exact file.
    print(f"published bind receipt for {receipt['handle']} to {target}")
    return target


if __name__ == "__main__":
    publish(sys.argv[1] if len(sys.argv) > 1 else "/output/PREDICTED.json")
