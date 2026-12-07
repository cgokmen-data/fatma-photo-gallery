"""Create optimized gallery images and their metadata manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import tempfile
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict
from urllib.parse import quote

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from PIL import Image, ImageOps, UnidentifiedImageError

if __package__:
    from .exif_reader import read_exif
else:
    from exif_reader import read_exif


LOGGER = logging.getLogger("gallery.image_processor")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SYNC_FOLDER = Path(__file__).resolve().parent
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
DEFAULT_CONFIG = SYNC_FOLDER / "config.local.json"
EXAMPLE_CONFIG = SYNC_FOLDER / "config.local.example.json"
METADATA_SCHEMA = SYNC_FOLDER / "metadata.schema.json"


@dataclass(frozen=True)
class ProcessorConfig:
    source_folder: Path
    gallery_images_folder: Path
    gallery_thumbnails_folder: Path
    metadata_path: Path
    webp_quality: int = 82
    max_image_width: int = 2560
    thumbnail_width: int = 400


class PhotoMetadata(TypedDict):
    id: str
    filename: str
    album: str
    relativePath: str
    title: str
    dateTaken: str
    width: int
    height: int
    camera: str | None
    lens: str | None
    iso: int | None
    aperture: float | None
    shutterSpeed: str | None
    imagePath: str
    thumbnailPath: str


@dataclass(frozen=True)
class ProcessingResult:
    success_count: int
    failed_files: tuple[str, ...]

    @property
    def error_count(self) -> int:
        return len(self.failed_files)


def _resolve_path(value: str, *, root: Path = PROJECT_ROOT) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def load_config(config_path: Path | None = None) -> ProcessorConfig:
    if config_path is None:
        config_path = DEFAULT_CONFIG if DEFAULT_CONFIG.is_file() else EXAMPLE_CONFIG

    try:
        raw_config = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in config file {config_path}: {error}") from error

    if not isinstance(raw_config, dict):
        raise ValueError(f"Config file must contain a JSON object: {config_path}")

    required_paths = (
        "source_folder",
        "gallery_images_folder",
        "gallery_thumbnails_folder",
    )
    for key in required_paths:
        value = raw_config.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Config setting {key!r} must be a non-empty path.")

    numeric_defaults = {
        "webp_quality": 82,
        "max_image_width": 2560,
        "thumbnail_width": 400,
    }
    numeric_settings: dict[str, int] = {}
    for key, default in numeric_defaults.items():
        value = raw_config.get(key, default)
        if type(value) is not int:
            raise ValueError(f"Config setting {key!r} must be an integer.")
        numeric_settings[key] = value

    quality = numeric_settings["webp_quality"]
    if not 1 <= quality <= 100:
        raise ValueError("Config setting 'webp_quality' must be between 1 and 100.")
    for key in ("max_image_width", "thumbnail_width"):
        if numeric_settings[key] < 1:
            raise ValueError(f"Config setting {key!r} must be greater than zero.")

    metadata_path = PROJECT_ROOT / "public" / "gallery" / "metadata.json"
    return ProcessorConfig(
        source_folder=_resolve_path(raw_config["source_folder"]),
        gallery_images_folder=_resolve_path(raw_config["gallery_images_folder"]),
        gallery_thumbnails_folder=_resolve_path(
            raw_config["gallery_thumbnails_folder"]
        ),
        metadata_path=metadata_path.resolve(),
        **numeric_settings,
    )


def _find_images(source_folder: Path) -> list[Path]:
    return sorted(
        (
            path
            for path in source_folder.rglob("*")
            if path.is_file() and path.suffix.casefold() in SUPPORTED_EXTENSIONS
        ),
        key=lambda path: path.relative_to(source_folder).as_posix().casefold(),
    )


def _make_title(filename: str) -> str:
    title = Path(filename).stem.replace("_", " ").replace("-", " ").strip()
    return title or filename


def _normalize_date_taken(value: str | None, source_path: Path) -> str:
    if value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            LOGGER.warning(
                "Invalid EXIF capture date for %s; using the file modification time.",
                source_path,
            )
        else:
            if parsed.tzinfo is None:
                LOGGER.warning(
                    "EXIF capture date for %s has no timezone; treating it as UTC.",
                    source_path,
                )
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.isoformat().replace("+00:00", "Z")

    modified_at = datetime.fromtimestamp(
        source_path.stat().st_mtime,
        tz=timezone.utc,
    )
    LOGGER.warning(
        "No EXIF capture date for %s; using its file modification time.",
        source_path,
    )
    return modified_at.isoformat(timespec="seconds").replace("+00:00", "Z")


def _resize_to_width(image: Image.Image, width: int) -> Image.Image:
    if image.width <= width:
        return image.copy()
    height = max(1, round(image.height * width / image.width))
    return image.resize((width, height), Image.Resampling.LANCZOS)


def _save_webp_atomic(
    image: Image.Image,
    destination: Path,
    *,
    quality: int,
    icc_profile: bytes | None,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent,
            prefix=f".{destination.stem}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

        image.save(
            temporary_path,
            format="WEBP",
            quality=quality,
            method=6,
            icc_profile=icc_profile,
        )
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def _public_path(path: Path, public_folder: Path) -> str:
    try:
        relative_path = path.resolve().relative_to(public_folder.resolve())
    except ValueError as error:
        raise ValueError(
            f"Gallery output must be inside the public folder: {path}"
        ) from error
    return f"/{quote(relative_path.as_posix(), safe='/')}"


def _process_image(
    source_path: Path,
    *,
    source_folder: Path,
    config: ProcessorConfig,
) -> PhotoMetadata:
    relative_path = source_path.relative_to(source_folder)
    photo_id = hashlib.sha256(relative_path.as_posix().encode("utf-8")).hexdigest()
    image_destination = config.gallery_images_folder / f"{photo_id}.webp"
    thumbnail_destination = config.gallery_thumbnails_folder / f"{photo_id}.webp"

    exif = read_exif(source_path)
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(source_path) as source_image:
            icc_profile = source_image.info.get("icc_profile")
            oriented_image = ImageOps.exif_transpose(source_image)
            try:
                width, height = oriented_image.size
                has_alpha = (
                    "A" in oriented_image.getbands()
                    or "transparency" in oriented_image.info
                )
                converted_image = oriented_image.convert(
                    "RGBA" if has_alpha else "RGB"
                )
                try:
                    web_image = _resize_to_width(
                        converted_image,
                        config.max_image_width,
                    )
                    try:
                        _save_webp_atomic(
                            web_image,
                            image_destination,
                            quality=config.webp_quality,
                            icc_profile=icc_profile,
                        )
                    finally:
                        web_image.close()

                    thumbnail = _resize_to_width(
                        converted_image,
                        config.thumbnail_width,
                    )
                    try:
                        _save_webp_atomic(
                            thumbnail,
                            thumbnail_destination,
                            quality=config.webp_quality,
                            icc_profile=icc_profile,
                        )
                    finally:
                        thumbnail.close()
                finally:
                    converted_image.close()
            finally:
                oriented_image.close()

    public_folder = config.metadata_path.parent.parent
    return {
        "id": photo_id,
        "filename": source_path.name,
        "album": relative_path.parent.name,
        "relativePath": relative_path.as_posix(),
        "title": _make_title(source_path.name),
        "dateTaken": _normalize_date_taken(exif["dateTaken"], source_path),
        "width": width,
        "height": height,
        "camera": exif["camera"],
        "lens": exif["lens"],
        "iso": exif["iso"],
        "aperture": exif["aperture"],
        "shutterSpeed": exif["shutterSpeed"],
        "imagePath": _public_path(image_destination, public_folder),
        "thumbnailPath": _public_path(thumbnail_destination, public_folder),
    }


def _write_metadata_atomic(
    metadata_path: Path,
    photos: list[PhotoMetadata],
) -> None:
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=metadata_path.parent,
            prefix=f".{metadata_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(photos, temporary_file, ensure_ascii=False, indent=2)
            temporary_file.write("\n")
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, metadata_path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def process_gallery(config: ProcessorConfig) -> ProcessingResult:
    """Process every supported image and atomically publish the metadata list."""
    source_folder = config.source_folder.resolve()
    if not source_folder.is_dir():
        raise NotADirectoryError(f"Source folder does not exist: {source_folder}")

    public_folder = config.metadata_path.resolve().parent.parent
    if (
        config.metadata_path.name != "metadata.json"
        or config.metadata_path.parent.name != "gallery"
    ):
        raise ValueError("metadata_path must point to public/gallery/metadata.json.")

    output_paths = (
        config.gallery_images_folder.resolve(),
        config.gallery_thumbnails_folder.resolve(),
        config.metadata_path.resolve(),
    )
    if output_paths[0] == output_paths[1]:
        raise ValueError("Image and thumbnail output folders must be different.")
    if any(
        path == source_folder or source_folder in path.parents
        for path in output_paths
    ):
        raise ValueError("Gallery output paths must not be inside the source folder.")
    for folder in output_paths[:2]:
        try:
            folder.relative_to(public_folder)
        except ValueError as error:
            raise ValueError(
                f"Gallery output folders must be inside {public_folder}: {folder}"
            ) from error
    if "WEBP" not in Image.registered_extensions().values():
        raise RuntimeError("The installed Pillow build does not support WebP.")

    schema = json.loads(METADATA_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    image_paths = _find_images(source_folder)
    if not image_paths:
        raise FileNotFoundError(
            f"No JPG, JPEG, PNG, or WEBP images found in {source_folder}"
        )

    config.gallery_images_folder.mkdir(parents=True, exist_ok=True)
    config.gallery_thumbnails_folder.mkdir(parents=True, exist_ok=True)

    photos: list[PhotoMetadata] = []
    failed_files: list[str] = []
    for source_path in image_paths:
        try:
            photo = _process_image(
                source_path,
                source_folder=source_folder,
                config=config,
            )
            validator.validate(photo)
        except (
            OSError,
            ValueError,
            UnidentifiedImageError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
            ValidationError,
        ) as error:
            relative_path = source_path.relative_to(source_folder).as_posix()
            LOGGER.exception("Could not process image %s: %s", relative_path, error)
            failed_files.append(relative_path)
            continue

        photos.append(photo)
        LOGGER.info("Processed %s", source_path)

    _write_metadata_atomic(config.metadata_path, photos)
    LOGGER.info(
        "Published metadata for %s photo(s) to %s; %s image(s) failed.",
        len(photos),
        config.metadata_path,
        len(failed_files),
    )
    return ProcessingResult(
        success_count=len(photos),
        failed_files=tuple(failed_files),
    )


def report_result(result: ProcessingResult) -> None:
    print(f"Başarı sayısı: {result.success_count}")
    print(f"Hata sayısı: {result.error_count}")
    if result.failed_files:
        print("Hata veren dosyalar:")
        for filename in result.failed_files:
            print(f"- {filename}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create WebP gallery images, thumbnails, and metadata.json."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to a JSON config file (defaults to config.local.json or the example).",
    )
    arguments = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        config = load_config(arguments.config)
        result = process_gallery(config)
    except (OSError, RuntimeError, SchemaError, ValueError) as error:
        LOGGER.error("%s", error)
        return 1

    report_result(result)
    return 1 if result.error_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
