"""Run the full photo-gallery synchronization workflow."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from jsonschema.exceptions import SchemaError

if __package__:
    from .image_processor import load_config, process_gallery, report_result
else:
    from image_processor import load_config, process_gallery, report_result


LOGGER = logging.getLogger("gallery.sync")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Process source photos and update the gallery metadata."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to a JSON config file (defaults to config.local.json or the example).",
    )
    parser.add_argument(
        "--rebuild-cache",
        action="store_true",
        help="Ignore the sync cache and regenerate it from all source images.",
    )
    arguments = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        config = load_config(arguments.config)
        result = process_gallery(config, rebuild_cache=arguments.rebuild_cache)
    except (OSError, RuntimeError, SchemaError, ValueError) as error:
        LOGGER.error("%s", error)
        return 1

    report_result(result)
    return 1 if result.error_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
