"""Read camera metadata from supported gallery image formats."""

from __future__ import annotations

import math
import re
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import TypedDict

from PIL import ExifTags, Image


_FORMAT_BY_EXTENSION = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
}


class ExifMetadata(TypedDict):
    """EXIF fields returned for each image, using None when unavailable."""

    camera: str | None
    lens: str | None
    iso: int | None
    aperture: float | None
    shutterSpeed: str | None
    dateTaken: str | None


def _text(value: object) -> str | None:
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    if not isinstance(value, str):
        return None

    result = value.replace("\x00", "").strip()
    return result or None


def _combined_text(*values: object) -> str | None:
    parts: list[str] = []
    seen: set[str] = set()
    for value in values:
        part = _text(value)
        if part and part.casefold() not in seen:
            parts.append(part)
            seen.add(part.casefold())
    return " ".join(parts) or None


def _number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _positive_integer(value: object) -> int | None:
    if isinstance(value, (tuple, list)):
        value = next(iter(value), None)
    number = _number(value)
    if number is None or number < 1 or not number.is_integer():
        return None
    return int(number)


def _first_positive_integer(*values: object) -> int | None:
    for value in values:
        result = _positive_integer(value)
        if result is not None:
            return result
    return None


def _aperture(exif_ifd: dict[int, object]) -> float | None:
    f_number_tag = ExifTags.Base.FNumber
    value = _number(exif_ifd.get(f_number_tag))
    if value is not None and value > 0:
        return value

    apex_value = _number(exif_ifd.get(ExifTags.Base.ApertureValue))
    if apex_value is None:
        return None
    try:
        result = math.pow(2.0, apex_value / 2.0)
    except OverflowError:
        return None
    return result if math.isfinite(result) and result > 0 else None


def _fraction(value: object) -> Fraction | None:
    if isinstance(value, bool):
        return None
    try:
        result = Fraction(value).limit_denominator(1_000_000)
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    return result if result > 0 else None


def _format_shutter_speed(exif_ifd: dict[int, object]) -> str | None:
    seconds = _fraction(exif_ifd.get(ExifTags.Base.ExposureTime))
    if seconds is None:
        apex_value = _number(exif_ifd.get(ExifTags.Base.ShutterSpeedValue))
        if apex_value is None:
            return None
        try:
            seconds = _fraction(math.pow(2.0, -apex_value))
        except OverflowError:
            return None
    if seconds is None:
        return None

    if seconds.denominator == 1:
        formatted = str(seconds.numerator)
    else:
        formatted = f"{seconds.numerator}/{seconds.denominator}"
    return f"{formatted} s"


def _date_taken(exif: Image.Exif, exif_ifd: dict[int, object]) -> str | None:
    date_fields = (
        (
            ExifTags.Base.DateTimeOriginal,
            ExifTags.Base.OffsetTimeOriginal,
            ExifTags.Base.SubsecTimeOriginal,
            exif_ifd,
        ),
        (
            ExifTags.Base.DateTimeDigitized,
            ExifTags.Base.OffsetTimeDigitized,
            ExifTags.Base.SubsecTimeDigitized,
            exif_ifd,
        ),
        (
            ExifTags.Base.DateTime,
            ExifTags.Base.OffsetTime,
            ExifTags.Base.SubsecTime,
            exif,
        ),
    )

    for date_tag, offset_tag, subsecond_tag, source in date_fields:
        raw_date = _text(source.get(date_tag))
        if raw_date is None:
            continue
        try:
            parsed = datetime.strptime(raw_date, "%Y:%m:%d %H:%M:%S")
        except ValueError:
            continue

        result = parsed.isoformat(timespec="seconds")
        subsecond = _text(source.get(subsecond_tag))
        if subsecond:
            digits = re.sub(r"\D", "", subsecond)[:6].rstrip("0")
            if digits:
                result += f".{digits}"

        offset = _text(source.get(offset_tag))
        if offset and re.fullmatch(r"[+-]\d{2}:?\d{2}", offset):
            if len(offset) == 5:
                offset = f"{offset[:3]}:{offset[3:]}"
            result += offset
        return result
    return None


def read_exif(image_path: str | Path) -> ExifMetadata:
    """Return normalized EXIF fields from a JPG, JPEG, PNG, or WEBP image.

    Missing or malformed optional EXIF values are returned as ``None``.
    MPO images using a JPG or JPEG extension are treated as JPEG images.
    File access errors, unreadable images, and extension/format mismatches
    are raised to the caller.
    """
    path = Path(image_path)
    expected_format = _FORMAT_BY_EXTENSION.get(path.suffix.casefold())
    if expected_format is None:
        raise ValueError(f"Unsupported image extension: {path.suffix or '(none)'}")

    with Image.open(path) as image:
        is_mpo_jpeg = expected_format == "JPEG" and image.format == "MPO"
        if image.format != expected_format and not is_mpo_jpeg:
            raise ValueError(
                f"Image format {image.format or '(unknown)'} does not match "
                f"the {path.suffix} extension."
            )

        exif = image.getexif()
        exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)

    iso = _first_positive_integer(
        exif_ifd.get(ExifTags.Base.ISOSpeedRatings),
        exif.get(ExifTags.Base.ISOSpeedRatings),
    )

    return {
        "camera": _combined_text(
            exif.get(ExifTags.Base.Make),
            exif.get(ExifTags.Base.Model),
        ),
        "lens": _combined_text(
            exif_ifd.get(ExifTags.Base.LensMake),
            exif_ifd.get(ExifTags.Base.LensModel),
        ),
        "iso": iso,
        "aperture": _aperture(exif_ifd),
        "shutterSpeed": _format_shutter_speed(exif_ifd),
        "dateTaken": _date_taken(exif, exif_ifd),
    }


__all__ = ["ExifMetadata", "read_exif"]
