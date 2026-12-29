"""
Write docs/study_manifest.schema.json: the manifest as JSON Schema.

    python scripts/dump_manifest_schema.py           # regenerate
    python scripts/dump_manifest_schema.py --check   # exit 1 if it is out of date

The file covers every available pack, so manifest authors can check a
manifest before uploading it (any JSON Schema validator).  A running API
serves the schema for the packs switched on at GET /manifest/schema.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

import manifest_schema  # noqa: E402
import packkit  # noqa: E402

OUT = API_DIR.parent.parent / "docs" / "study_manifest.schema.json"


def render() -> str:
    schema = manifest_schema.json_schema(packkit.select("all"))
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if the file is stale")
    args = parser.parse_args()
    text = render()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT} is out of date: run python apps/api/scripts/dump_manifest_schema.py")
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
