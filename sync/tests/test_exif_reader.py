import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from PIL import ExifTags, Image

from sync.exif_reader import read_exif


def _app_segment(marker: int, payload: bytes) -> bytes:
    return (
        b"\xff"
        + bytes([marker])
        + (len(payload) + 2).to_bytes(2, "big")
        + payload
    )


def _iptc_record(record: int, dataset: int, value: bytes) -> bytes:
    return (
        b"\x1c"
        + bytes([record, dataset])
        + len(value).to_bytes(2, "big")
        + value
    )


def _photoshop_iptc(iptc_data: bytes) -> bytes:
    resource = (
        b"8BIM"
        + (0x0404).to_bytes(2, "big")
        + b"\x00\x00"
        + len(iptc_data).to_bytes(4, "big")
        + iptc_data
    )
    if len(iptc_data) % 2:
        resource += b"\x00"
    return b"Photoshop 3.0\x00" + resource


class ExifKeywordTests(unittest.TestCase):
    def test_reads_exif_iptc_and_xmp_keywords(self) -> None:
        exif = Image.Exif()
        exif[ExifTags.Base.XPKeywords] = (
            "Gün doğumu; Sahil".encode("utf-16le") + b"\x00\x00"
        )
        jpeg = BytesIO()
        with Image.new("RGB", (16, 8), "white") as image:
            image.save(jpeg, format="JPEG", exif=exif)

        iptc_data = (
            _iptc_record(1, 90, b"\x1b%G")
            + _iptc_record(2, 25, "İzmir".encode("utf-8"))
            + _iptc_record(2, 25, b"Fas")
        )
        xmp = (
            b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
            b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
            b'xmlns:dc="http://purl.org/dc/elements/1.1/">'
            b'<rdf:Description dc:subject="Attribute keyword"/>'
            b"<rdf:Description><dc:subject><rdf:Bag>"
            b"<rdf:li>Fas</rdf:li><rdf:li>Mavi</rdf:li>"
            b"</rdf:Bag></dc:subject></rdf:Description></rdf:RDF></x:xmpmeta>"
        )
        source = jpeg.getvalue()
        photo = (
            source[:2]
            + _app_segment(0xE1, b"http://ns.adobe.com/xap/1.0/\x00" + xmp)
            + _app_segment(0xED, _photoshop_iptc(iptc_data))
            + source[2:]
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "keywords.jpg"
            path.write_bytes(photo)

            keywords = read_exif(path)["keywords"]

        self.assertEqual(
            set(keywords),
            {
                "Gün doğumu",
                "Sahil",
                "İzmir",
                "Fas",
                "Mavi",
                "Attribute keyword",
            },
        )


if __name__ == "__main__":
    unittest.main()
