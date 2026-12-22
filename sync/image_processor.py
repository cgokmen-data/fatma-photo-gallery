"""Create optimized gallery images and their metadata manifest."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import os
import tempfile
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypedDict, TypeGuard
from urllib.parse import quote, urlparse

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from PIL import Image, ImageOps, UnidentifiedImageError

if __package__:
    from .exif_reader import read_exif
    from .tagging import TagRules, load_tag_rules, sort_unique_tags, tags_for_photo
else:
    from exif_reader import read_exif
    from tagging import TagRules, load_tag_rules, sort_unique_tags, tags_for_photo


LOGGER = logging.getLogger("gallery.image_processor")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SYNC_FOLDER = Path(__file__).resolve().parent
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
DEFAULT_CONFIG = SYNC_FOLDER / "config.local.json"
EXAMPLE_CONFIG = SYNC_FOLDER / "config.local.example.json"
METADATA_SCHEMA = SYNC_FOLDER / "metadata.schema.json"
TAGS_CONFIG = SYNC_FOLDER / "tags.json"
SYNC_CACHE_PATH = SYNC_FOLDER / ".sync_cache.json"
CACHE_VERSION = 1


@dataclass(frozen=True)
class R2Settings:
    account_id: str
    access_key_id: str
    secret_access_key: str
    bucket_name: str = "fatma-photo-gallery"
    public_url: str = ""


@dataclass(frozen=True)
class ProcessorConfig:
    source_folder: Path
    gallery_images_folder: Path
    gallery_thumbnails_folder: Path
    metadata_path: Path
    webp_quality: int = 82
    max_image_width: int = 2560
    thumbnail_width: int = 400
    r2: R2Settings | None = None
    cache_path: Path | None = None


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
    tags: list[str]
    imagePath: str
    thumbnailPath: str


class GalleryManifest(TypedDict):
    photos: list[PhotoMetadata]
    tags: list[str]


class CachedOutput(TypedDict):
    key: str
    size: int
    etag: str


class CacheEntry(TypedDict):
    size: int
    mtime_ns: int
    photo: PhotoMetadata
    image: CachedOutput
    thumbnail: CachedOutput


class R2Object(TypedDict):
    Size: int
    ETag: str


@dataclass(frozen=True)
class ProcessedPhoto:
    photo: PhotoMetadata
    image: CachedOutput
    thumbnail: CachedOutput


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

    r2_keys = ("r2_account_id", "r2_access_key_id", "r2_secret_access_key")
    r2_values: dict[str, str] = {}
    for key in (*r2_keys, "r2_bucket_name", "r2_public_url"):
        value = raw_config.get(key, "")
        if not isinstance(value, str):
            raise ValueError(f"Config setting {key!r} must be a string.")
        r2_values[key] = value.strip()

    configured_credentials = [bool(r2_values[key]) for key in r2_keys]
    if any(configured_credentials) and not all(configured_credentials):
        raise ValueError(
            "R2 account ID, access key ID, and secret access key must all be set."
        )
    r2_settings = None
    if all(configured_credentials):
        r2_settings = R2Settings(
            account_id=r2_values["r2_account_id"],
            access_key_id=r2_values["r2_access_key_id"],
            secret_access_key=r2_values["r2_secret_access_key"],
            bucket_name=r2_values["r2_bucket_name"] or "fatma-photo-gallery",
            public_url=r2_values["r2_public_url"].rstrip("/"),
        )

    metadata_path = PROJECT_ROOT / "public" / "gallery" / "metadata.json"
    return ProcessorConfig(
        source_folder=_resolve_path(raw_config["source_folder"]),
        gallery_images_folder=_resolve_path(raw_config["gallery_images_folder"]),
        gallery_thumbnails_folder=_resolve_path(
            raw_config["gallery_thumbnails_folder"]
        ),
        metadata_path=metadata_path.resolve(),
        r2=r2_settings,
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
    object_key: str,
    quality: int,
    icc_profile: bytes | None,
) -> CachedOutput:
    content = _encode_webp(image, quality=quality, icc_profile=icc_profile)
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
            temporary_file.write(content)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
    return _cached_output(object_key, content)


def _encode_webp(
    image: Image.Image,
    *,
    quality: int,
    icc_profile: bytes | None,
) -> bytes:
    buffer = io.BytesIO()
    image.save(
        buffer,
        format="WEBP",
        quality=quality,
        method=6,
        icc_profile=icc_profile,
    )
    return buffer.getvalue()


def _cached_output(object_key: str, content: bytes) -> CachedOutput:
    return {
        "key": object_key,
        "size": len(content),
        "etag": hashlib.md5(content).hexdigest(),
    }


def _create_r2_client(config: R2Settings) -> Any:
    try:
        import boto3
        from botocore.exceptions import BotoCoreError
    except ImportError as error:
        raise RuntimeError(
            "Cloudflare R2 sync requires boto3; install requirements.txt."
        ) from error

    if "://" in config.account_id:
        parsed_endpoint = urlparse(config.account_id)
        if (
            parsed_endpoint.scheme != "https"
            or not parsed_endpoint.hostname
            or not parsed_endpoint.hostname.endswith(".r2.cloudflarestorage.com")
            or parsed_endpoint.path not in {"", "/"}
            or parsed_endpoint.query
            or parsed_endpoint.fragment
            or parsed_endpoint.username
            or parsed_endpoint.password
            or parsed_endpoint.port
        ):
            raise ValueError(
                "r2_account_id must be an account ID or an HTTPS "
                "Cloudflare R2 endpoint URL."
            )
        endpoint_url = f"https://{parsed_endpoint.hostname}"
    else:
        endpoint_url = (
            f"https://{config.account_id}.r2.cloudflarestorage.com"
        )

    try:
        return boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=config.access_key_id,
            aws_secret_access_key=config.secret_access_key,
            region_name="auto",
        )
    except BotoCoreError as error:
        raise RuntimeError(f"Could not configure Cloudflare R2: {error}") from error


def _upload_webp_if_changed(
    image: Image.Image,
    *,
    object_key: str,
    config: ProcessorConfig,
    r2_client: Any,
    existing_objects: dict[str, R2Object],
    icc_profile: bytes | None,
) -> CachedOutput:
    if config.r2 is None:
        raise ValueError("Cloudflare R2 settings are required for an R2 upload.")
    content = _encode_webp(
        image,
        quality=config.webp_quality,
        icc_profile=icc_profile,
    )
    output = _cached_output(object_key, content)
    if _r2_object_matches(output, existing_objects.get(object_key)):
        return output

    from botocore.exceptions import BotoCoreError

    try:
        r2_client.put_object(
            Bucket=config.r2.bucket_name,
            Key=object_key,
            Body=content,
            ContentType="image/webp",
            CacheControl="public, max-age=31536000, immutable",
        )
    except BotoCoreError as error:
        raise RuntimeError(
            f"Could not upload Cloudflare R2 object {object_key}: {error}"
        ) from error
    existing_objects[object_key] = {
        "Size": output["size"],
        "ETag": f'"{output["etag"]}"',
    }
    return output


def _r2_object_matches(
    output: CachedOutput,
    existing: R2Object | None,
) -> bool:
    return (
        existing is not None
        and existing["Size"] == output["size"]
        and existing["ETag"].strip('"') == output["etag"]
    )


def _list_r2_objects(r2_client: Any, settings: R2Settings) -> dict[str, R2Object]:
    from botocore.exceptions import BotoCoreError

    existing_objects: dict[str, R2Object] = {}
    try:
        paginator = r2_client.get_paginator("list_objects_v2")
        for prefix in ("images/", "thumbnails/"):
            pages = paginator.paginate(Bucket=settings.bucket_name, Prefix=prefix)
            for page in pages:
                for item in page.get("Contents", []):
                    key = item.get("Key")
                    size = item.get("Size")
                    etag = item.get("ETag")
                    if (
                        isinstance(key, str)
                        and isinstance(size, int)
                        and isinstance(etag, str)
                    ):
                        existing_objects[key] = {"Size": size, "ETag": etag}
    except BotoCoreError as error:
        raise RuntimeError(f"Could not list Cloudflare R2 objects: {error}") from error
    return existing_objects


def _remove_stale_r2_objects(
    r2_client: Any,
    *,
    settings: R2Settings,
    existing_objects: dict[str, R2Object],
    photos: list[PhotoMetadata],
) -> None:
    from botocore.exceptions import BotoCoreError

    expected_keys = {
        f"{folder}/{photo['id']}.webp"
        for photo in photos
        for folder in ("images", "thumbnails")
    }
    stale_keys = [
        key
        for key in existing_objects
        if key.startswith(("images/", "thumbnails/")) and key not in expected_keys
    ]
    try:
        for start in range(0, len(stale_keys), 1000):
            batch = stale_keys[start : start + 1000]
            response = r2_client.delete_objects(
                Bucket=settings.bucket_name,
                Delete={
                    "Objects": [{"Key": key} for key in batch],
                    "Quiet": True,
                },
            )
            errors = response.get("Errors", [])
            if errors:
                keys = ", ".join(item.get("Key", "<unknown>") for item in errors)
                raise RuntimeError(
                    f"Could not remove stale Cloudflare R2 objects: {keys}"
                )
    except BotoCoreError as error:
        raise RuntimeError(f"Could not reconcile Cloudflare R2 objects: {error}") from error

    if stale_keys:
        LOGGER.info("Removed %s stale object(s) from Cloudflare R2.", len(stale_keys))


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
    tag_rules: TagRules,
    r2_client: Any | None = None,
    existing_r2_objects: dict[str, R2Object],
) -> ProcessedPhoto:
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
                        if r2_client is None:
                            image_output = _save_webp_atomic(
                                web_image,
                                image_destination,
                                object_key=f"images/{photo_id}.webp",
                                quality=config.webp_quality,
                                icc_profile=icc_profile,
                            )
                        else:
                            image_output = _upload_webp_if_changed(
                                web_image,
                                object_key=f"images/{photo_id}.webp",
                                config=config,
                                r2_client=r2_client,
                                existing_objects=existing_r2_objects,
                                icc_profile=icc_profile,
                            )
                    finally:
                        web_image.close()

                    thumbnail = _resize_to_width(
                        converted_image,
                        config.thumbnail_width,
                    )
                    try:
                        if r2_client is None:
                            thumbnail_output = _save_webp_atomic(
                                thumbnail,
                                thumbnail_destination,
                                object_key=f"thumbnails/{photo_id}.webp",
                                quality=config.webp_quality,
                                icc_profile=icc_profile,
                            )
                        else:
                            thumbnail_output = _upload_webp_if_changed(
                                thumbnail,
                                object_key=f"thumbnails/{photo_id}.webp",
                                config=config,
                                r2_client=r2_client,
                                existing_objects=existing_r2_objects,
                                icc_profile=icc_profile,
                            )
                    finally:
                        thumbnail.close()
                finally:
                    converted_image.close()
            finally:
                oriented_image.close()

    public_folder = config.metadata_path.parent.parent
    return ProcessedPhoto(
        photo={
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
            "tags": tags_for_photo(exif["keywords"], relative_path, tag_rules),
            "imagePath": _public_path(image_destination, public_folder),
            "thumbnailPath": _public_path(thumbnail_destination, public_folder),
        },
        image=image_output,
        thumbnail=thumbnail_output,
    )


def _is_cached_output(value: object) -> TypeGuard[CachedOutput]:
    return (
        isinstance(value, dict)
        and isinstance(value.get("key"), str)
        and type(value.get("size")) is int
        and value["size"] >= 0
        and isinstance(value.get("etag"), str)
    )


def _is_photo_metadata(value: object) -> TypeGuard[PhotoMetadata]:
    return (
        isinstance(value, dict)
        and isinstance(value.get("id"), str)
        and isinstance(value.get("relativePath"), str)
        and isinstance(value.get("imagePath"), str)
        and isinstance(value.get("thumbnailPath"), str)
        and isinstance(value.get("tags"), list)
    )


def _is_cache_entry(value: object) -> TypeGuard[CacheEntry]:
    return (
        isinstance(value, dict)
        and type(value.get("size")) is int
        and value["size"] >= 0
        and type(value.get("mtime_ns")) is int
        and value["mtime_ns"] >= 0
        and _is_photo_metadata(value.get("photo"))
        and _is_cached_output(value.get("image"))
        and _is_cached_output(value.get("thumbnail"))
    )


def _cache_signature(
    config: ProcessorConfig,
    tag_rules: TagRules,
) -> str:
    signature_data = {
        "version": CACHE_VERSION,
        "source_folder": config.source_folder.resolve().as_posix(),
        "webp_quality": config.webp_quality,
        "max_image_width": config.max_image_width,
        "thumbnail_width": config.thumbnail_width,
        "tag_rules": tag_rules,
    }
    encoded = json.dumps(
        signature_data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _load_sync_cache(
    cache_path: Path,
    *,
    signature: str,
    rebuild_cache: bool,
) -> dict[str, CacheEntry]:
    if rebuild_cache or not cache_path.exists():
        return {}
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Sync cache is invalid at {cache_path}; rerun with --rebuild-cache."
        ) from error

    if (
        not isinstance(cache, dict)
        or cache.get("version") != CACHE_VERSION
        or not isinstance(cache.get("signature"), str)
        or not isinstance(cache.get("photos"), dict)
    ):
        raise ValueError(
            f"Sync cache has an unsupported format at {cache_path}; "
            "rerun with --rebuild-cache."
        )
    if cache["signature"] != signature:
        LOGGER.info("Sync cache settings changed; rebuilding cached entries.")
        return {}

    entries: dict[str, CacheEntry] = {}
    for relative_path, entry in cache["photos"].items():
        if isinstance(relative_path, str) and _is_cache_entry(entry):
            entries[relative_path] = entry
        else:
            LOGGER.warning("Ignoring invalid sync cache entry: %s", relative_path)
    return entries


def _cached_photo_is_usable(
    relative_path: str,
    entry: CacheEntry,
    *,
    size: int,
    mtime_ns: int,
    config: ProcessorConfig,
    r2_client: Any | None,
    existing_r2_objects: dict[str, R2Object],
    photo_validator: Draft202012Validator,
) -> bool:
    if entry["size"] != size or entry["mtime_ns"] != mtime_ns:
        return False
    expected_id = hashlib.sha256(relative_path.encode("utf-8")).hexdigest()
    photo = entry["photo"]
    expected_image_key = f"images/{expected_id}.webp"
    expected_thumbnail_key = f"thumbnails/{expected_id}.webp"
    if (
        photo["id"] != expected_id
        or entry["image"]["key"] != expected_image_key
        or entry["thumbnail"]["key"] != expected_thumbnail_key
    ):
        return False
    try:
        photo_validator.validate(photo)
    except ValidationError:
        return False

    if r2_client is not None:
        return (
            _r2_object_matches(
                entry["image"],
                existing_r2_objects.get(expected_image_key),
            )
            and _r2_object_matches(
                entry["thumbnail"],
                existing_r2_objects.get(expected_thumbnail_key),
            )
        )

    image_path = config.gallery_images_folder / f"{expected_id}.webp"
    thumbnail_path = config.gallery_thumbnails_folder / f"{expected_id}.webp"
    return (
        image_path.is_file()
        and thumbnail_path.is_file()
        and image_path.stat().st_size == entry["image"]["size"]
        and thumbnail_path.stat().st_size == entry["thumbnail"]["size"]
    )


def _write_json_atomic(destination: Path, value: object) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(value, temporary_file, ensure_ascii=False, indent=2)
            temporary_file.write("\n")
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def _write_metadata_atomic(
    metadata_path: Path,
    manifest: GalleryManifest,
) -> None:
    _write_json_atomic(metadata_path, manifest)


def _write_sync_cache_atomic(
    cache_path: Path,
    *,
    signature: str,
    photos: dict[str, CacheEntry],
) -> None:
    _write_json_atomic(
        cache_path,
        {
            "version": CACHE_VERSION,
            "signature": signature,
            "photos": photos,
        },
    )


def process_gallery(
    config: ProcessorConfig,
    *,
    rebuild_cache: bool = False,
) -> ProcessingResult:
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
    photo_validator = Draft202012Validator(schema["$defs"]["photo"])
    manifest_validator = Draft202012Validator(schema)
    tag_rules = load_tag_rules(TAGS_CONFIG)
    cache_signature = _cache_signature(config, tag_rules)
    cache_path = config.cache_path or SYNC_CACHE_PATH
    cached_entries = _load_sync_cache(
        cache_path,
        signature=cache_signature,
        rebuild_cache=rebuild_cache,
    )

    image_paths = _find_images(source_folder)
    if not image_paths and config.r2 is None:
        raise FileNotFoundError(
            f"No JPG, JPEG, PNG, or WEBP images found in {source_folder}"
        )

    r2_client = _create_r2_client(config.r2) if config.r2 is not None else None
    existing_r2_objects = (
        _list_r2_objects(r2_client, config.r2)
        if r2_client is not None and config.r2 is not None
        else {}
    )
    if r2_client is None:
        config.gallery_images_folder.mkdir(parents=True, exist_ok=True)
        config.gallery_thumbnails_folder.mkdir(parents=True, exist_ok=True)

    photos: list[PhotoMetadata] = []
    failed_files: list[str] = []
    updated_cache: dict[str, CacheEntry] = {}
    for source_path in image_paths:
        relative_path = source_path.relative_to(source_folder).as_posix()
        try:
            source_stat = source_path.stat()
            cached_entry = cached_entries.get(relative_path)
            if cached_entry is not None and _cached_photo_is_usable(
                relative_path,
                cached_entry,
                size=source_stat.st_size,
                mtime_ns=source_stat.st_mtime_ns,
                config=config,
                r2_client=r2_client,
                existing_r2_objects=existing_r2_objects,
                photo_validator=photo_validator,
            ):
                photos.append(cached_entry["photo"])
                updated_cache[relative_path] = cached_entry
                LOGGER.info("Using cached metadata for %s", source_path)
                continue

            processed = _process_image(
                source_path,
                source_folder=source_folder,
                config=config,
                tag_rules=tag_rules,
                r2_client=r2_client,
                existing_r2_objects=existing_r2_objects,
            )
            photo_validator.validate(processed.photo)
            photos.append(processed.photo)
            updated_cache[relative_path] = {
                "size": source_stat.st_size,
                "mtime_ns": source_stat.st_mtime_ns,
                "photo": processed.photo,
                "image": processed.image,
                "thumbnail": processed.thumbnail,
            }
        except (
            OSError,
            ValueError,
            UnidentifiedImageError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
            ValidationError,
        ) as error:
            LOGGER.exception("Could not process image %s: %s", relative_path, error)
            failed_files.append(relative_path)
            continue

        LOGGER.info("Processed %s", source_path)

    if r2_client is not None and config.r2 is not None and not failed_files:
        _remove_stale_r2_objects(
            r2_client,
            settings=config.r2,
            existing_objects=existing_r2_objects,
            photos=photos,
        )
    elif r2_client is not None:
        LOGGER.warning(
            "Skipping Cloudflare R2 cleanup because some source images failed."
        )

    manifest: GalleryManifest = {
        "photos": photos,
        "tags": sort_unique_tags(
            [tag for photo in photos for tag in photo["tags"]]
        ),
    }
    manifest_validator.validate(manifest)
    _write_metadata_atomic(config.metadata_path, manifest)
    _write_sync_cache_atomic(
        cache_path,
        signature=cache_signature,
        photos=updated_cache,
    )
    LOGGER.info(
        "Published metadata for %s photo(s) to %s; %s image(s) failed.",
        len(manifest["photos"]),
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
    parser.add_argument(
        "--rebuild-cache",
        action="store_true",
        help="Ignore the sync cache and regenerate it from all source images.",
    )
    arguments = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO,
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
