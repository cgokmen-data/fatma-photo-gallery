"""Read camera metadata from supported gallery image formats."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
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
    keywords: list[str]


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


def _keyword_values(value: object, *, encoding: str = "utf-8") -> list[str]:
    if isinstance(value, bytes):
        if encoding == "utf-8" and len(value) % 2 == 0 and b"\x00" in value[1::2]:
            encoding = "utf-16le"
        try:
            value = value.decode(encoding, errors="replace")
        except LookupError:
            value = value.decode("utf-8", errors="replace")

    if isinstance(value, str):
        candidates = re.split(r"[;\x00]+", value)
    elif isinstance(value, (tuple, list)):
        candidates = [
            candidate
            for item in value
            for candidate in _keyword_values(item, encoding=encoding)
        ]
    else:
        return []

    return [candidate.strip() for candidate in candidates if candidate.strip()]


def _iptc_records(data: bytes) -> list[tuple[int, int, bytes]]:
    records: list[tuple[int, int, bytes]] = []
    offset = 0
    while offset < len(data):
        marker = data.find(b"\x1c", offset)
        if marker < 0 or marker + 5 > len(data):
            break
        record_number = data[marker + 1]
        dataset_number = data[marker + 2]
        length = int.from_bytes(data[marker + 3 : marker + 5], "big")
        value_start = marker + 5
        if length & 0x8000:
            length_bytes = length & 0x7FFF
            length_end = value_start + length_bytes
            if length_bytes == 0 or length_end > len(data):
                break
            length = int.from_bytes(data[value_start:length_end], "big")
            value_start = length_end
        value_end = value_start + length
        if value_end > len(data):
            break
        records.append((record_number, dataset_number, data[value_start:value_end]))
        offset = value_end
    return records


def _iptc_keywords(photoshop: object) -> list[str]:
    if not isinstance(photoshop, dict):
        return []
    iptc_data = photoshop.get(0x0404)
    if not isinstance(iptc_data, bytes):
        return []

    records = _iptc_records(iptc_data)
    encoding = (
        "utf-8"
        if any(
            record == 1 and dataset == 90 and value == b"\x1b%G"
            for record, dataset, value in records
        )
        else "latin-1"
    )
    return [
        keyword
        for record, dataset, value in records
        if record == 2 and dataset == 25
        for keyword in _keyword_values(value, encoding=encoding)
    ]


def _xmp_keywords(value: object) -> list[str]:
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    if not isinstance(value, str):
        return []
    try:
        root = ET.fromstring(value)
    except ET.ParseError:
        return []

    keywords: list[str] = []
    keyword_properties = {"subject", "keywords", "keyword", "hierarchicalsubject"}
    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        local_name = element.tag.rsplit("}", 1)[-1].casefold()
        for attribute, attribute_value in element.attrib.items():
            attribute_name = attribute.rsplit("}", 1)[-1].casefold()
            if attribute_name in keyword_properties:
                keywords.extend(_keyword_values(attribute_value))
        if local_name not in keyword_properties:
            continue
        if element.text and not list(element):
            keywords.extend(_keyword_values(element.text))
        for descendant in element.iter():
            if descendant is not element and not list(descendant) and descendant.text:
                keywords.extend(_keyword_values(descendant.text))
    return keywords


def _keywords(exif: Image.Exif, image_info: dict[str, object]) -> list[str]:
    keywords: list[str] = []
    for tag in (ExifTags.Base.XPKeywords, ExifTags.Base.XPSubject):
        keywords.extend(_keyword_values(exif.get(tag)))
    keywords.extend(_iptc_keywords(image_info.get("photoshop")))
    for key in ("xmp", "XML:com.adobe.xmp"):
        keywords.extend(_xmp_keywords(image_info.get(key)))
    return keywords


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
        keywords = _keywords(exif, image.info)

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
        "keywords": keywords,
    }


__all__ = ["ExifMetadata", "read_exif"]
