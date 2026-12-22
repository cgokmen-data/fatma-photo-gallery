import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import ExifTags, Image
from PIL.TiffImagePlugin import IFDRational
from jsonschema import Draft202012Validator
from botocore.exceptions import ClientError

from sync.image_processor import (
    ProcessorConfig,
    R2Settings,
    _create_r2_client,
    process_gallery,
)


class FakeR2Client:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.uploads: list[str] = []
        self.upload_options: list[dict[str, object]] = []

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, object]:
        del Bucket
        if Key not in self.objects:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "Not found"}},
                "HeadObject",
            )
        content = self.objects[Key]
        return {
            "ContentLength": len(content),
            "ETag": f'"{hashlib.md5(content).hexdigest()}"',
        }

    def put_object(self, **request: object) -> None:
        key = str(request["Key"])
        self.objects[key] = bytes(request["Body"])
        self.uploads.append(key)
        self.upload_options.append(request)

    def list_objects_v2(self, *, Bucket: str, Prefix: str) -> dict[str, object]:
        del Bucket
        return {
            "Contents": [
                {"Key": key} for key in self.objects if key.startswith(Prefix)
            ],
            "IsTruncated": False,
        }

    def delete_objects(self, **request: object) -> dict[str, object]:
        del request["Bucket"]
        delete = request["Delete"]
        for item in delete["Objects"]:
            self.objects.pop(item["Key"], None)
        return {"Errors": []}


class ImageProcessorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.source_folder = self.root / "source"
        self.public_folder = self.root / "public"
        self.gallery_folder = self.public_folder / "gallery"
        self.images_folder = self.gallery_folder / "images"
        self.thumbnails_folder = self.gallery_folder / "thumbnails"
        self.metadata_path = self.gallery_folder / "metadata.json"
        self.source_folder.mkdir()
        self.config = ProcessorConfig(
            source_folder=self.source_folder,
            gallery_images_folder=self.images_folder,
            gallery_thumbnails_folder=self.thumbnails_folder,
            metadata_path=self.metadata_path,
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_r2_client_accepts_endpoint_url_in_account_setting(self) -> None:
        settings = R2Settings(
            account_id="https://account.r2.cloudflarestorage.com",
            access_key_id="key",
            secret_access_key="secret",
        )

        with patch("boto3.client") as boto_client:
            _create_r2_client(settings)

        boto_client.assert_called_once_with(
            "s3",
            endpoint_url="https://account.r2.cloudflarestorage.com",
            aws_access_key_id="key",
            aws_secret_access_key="secret",
            region_name="auto",
        )

    def _save_image(
        self,
        relative_path: str,
        image_format: str,
        size: tuple[int, int],
        *,
        exif: Image.Exif | None = None,
        mode: str = "RGB",
    ) -> Path:
        path = self.source_folder / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new(mode, size, "navy")
        try:
            if mode == "RGBA":
                image.putpixel((0, 0), (0, 0, 0, 0))
            image.save(
                path,
                format=image_format,
                exif=exif.tobytes() if exif else b"",
            )
        finally:
            image.close()
        return path

    def test_processes_supported_formats_and_writes_valid_manifest(self) -> None:
        source_paths = [
            self._save_image("landscape.jpg", "JPEG", (3000, 1500)),
            self._save_image("portrait.JPEG", "JPEG", (200, 400)),
            self._save_image(
                "nested/transparent.png",
                "PNG",
                (800, 400),
                mode="RGBA",
            ),
            self._save_image("web-photo.webp", "WEBP", (600, 300)),
        ]
        fixed_timestamp = 1_704_067_200
        for path in source_paths:
            os.utime(path, (fixed_timestamp, fixed_timestamp))
        self._save_image("ignored.gif", "GIF", (20, 20))

        result = process_gallery(self.config)

        self.assertEqual(result.success_count, 4)
        self.assertEqual(result.error_count, 0)
        manifest = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        photos = manifest["photos"]
        self.assertEqual(len(photos), result.success_count)
        self.assertEqual(manifest["tags"], ["nested"])
        self.assertEqual(photos[0]["dateTaken"], "2024-01-01T00:00:00Z")
        schema = json.loads(
            (Path(__file__).parents[1] / "metadata.schema.json").read_text(
                encoding="utf-8"
            )
        )
        manifest_validator = Draft202012Validator(schema)
        photo_validator = Draft202012Validator(schema["$defs"]["photo"])
        manifest_validator.validate(manifest)
        for photo in photos:
            photo_validator.validate(photo)
            self.assertTrue(
                (self.public_folder / photo["imagePath"].lstrip("/")).is_file()
            )
            self.assertTrue(
                (self.public_folder / photo["thumbnailPath"].lstrip("/")).is_file()
            )

        transparent_photo = next(
            photo for photo in photos if photo["filename"] == "transparent.png"
        )
        self.assertEqual(transparent_photo["album"], "nested")
        self.assertEqual(transparent_photo["relativePath"], "nested/transparent.png")
        legacy_photo = {
            key: value
            for key, value in transparent_photo.items()
            if key not in {"album", "relativePath"}
        }
        photo_validator.validate(legacy_photo)

        landscape = next(photo for photo in photos if photo["filename"] == "landscape.jpg")
        with Image.open(
            self.public_folder / landscape["imagePath"].lstrip("/")
        ) as image:
            self.assertEqual(image.format, "WEBP")
            self.assertEqual(image.size, (2560, 1280))
        with Image.open(
            self.public_folder / landscape["thumbnailPath"].lstrip("/")
        ) as image:
            self.assertEqual(image.size, (400, 200))

        with Image.open(
            self.public_folder / transparent_photo["imagePath"].lstrip("/")
        ) as image:
            self.assertEqual(image.mode, "RGBA")

    def test_extracts_exif_fields_and_normalizes_naive_date_to_utc(self) -> None:
        exif = Image.Exif()
        exif[ExifTags.Base.Make] = "Example"
        exif[ExifTags.Base.Model] = "Camera"
        exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
        exif_ifd.update(
            {
                ExifTags.Base.LensModel: "Prime 50mm",
                ExifTags.Base.ISOSpeedRatings: 100,
                ExifTags.Base.FNumber: IFDRational(28, 10),
                ExifTags.Base.ExposureTime: IFDRational(1, 125),
                ExifTags.Base.DateTimeOriginal: "2023:05:06 07:08:09",
            }
        )
        self._save_image("with-exif.jpg", "JPEG", (64, 32), exif=exif)

        result = process_gallery(self.config)

        self.assertEqual(result.success_count, 1)
        photo = json.loads(self.metadata_path.read_text(encoding="utf-8"))[
            "photos"
        ][0]
        self.assertEqual(photo["camera"], "Example Camera")
        self.assertEqual(photo["lens"], "Prime 50mm")
        self.assertEqual(photo["iso"], 100)
        self.assertEqual(photo["aperture"], 2.8)
        self.assertEqual(photo["shutterSpeed"], "1/125 s")
        self.assertEqual(photo["dateTaken"], "2023-05-06T07:08:09Z")

    def test_merges_exif_folder_and_custom_tags_in_turkish_order(self) -> None:
        exif = Image.Exif()
        exif[ExifTags.Base.XPKeywords] = (
            "Gün doğumu; İzmir".encode("utf-16le") + b"\x00\x00"
        )
        self._save_image(
            "en güzel 2025/Ülkeler/Fas/desert.jpg",
            "JPEG",
            (64, 32),
            exif=exif,
        )
        self._save_image("root.jpg", "JPEG", (64, 32))
        tags_path = self.root / "tags.json"
        tags_path.write_text(
            json.dumps(
                {
                    "by_folder": {
                        "en güzel 2025": ["Seyahat"],
                        "en güzel 2025\\Ülkeler\\Fas": ["Afrika", "Çöl"],
                        "Fas": ["çöl"],
                    },
                    "by_file": {
                        "en güzel 2025\\Ülkeler\\Fas\\desert.jpg": ["İzmir", "Özel"]
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        expected_tags = [
            "Afrika",
            "Çöl",
            "en güzel 2025",
            "Fas",
            "Gün doğumu",
            "İzmir",
            "Özel",
            "Seyahat",
            "Ülkeler",
        ]

        with patch("sync.image_processor.TAGS_CONFIG", tags_path):
            result = process_gallery(self.config)

        self.assertEqual(result.success_count, 2)
        manifest = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        tagged_photo = next(
            photo
            for photo in manifest["photos"]
            if photo["filename"] == "desert.jpg"
        )
        root_photo = next(
            photo for photo in manifest["photos"] if photo["filename"] == "root.jpg"
        )
        self.assertEqual(tagged_photo["tags"], expected_tags)
        self.assertEqual(root_photo["tags"], [])
        self.assertEqual(manifest["tags"], expected_tags)

    def test_processes_mpo_image_with_jpeg_extension(self) -> None:
        source_path = self.source_folder / "Bangladeş" / "stereo.jpg"
        source_path.parent.mkdir(parents=True)
        with (
            Image.new("RGB", (32, 24), "navy") as first_image,
            Image.new("RGB", (16, 12), "gold") as second_image,
        ):
            first_image.save(
                source_path,
                format="MPO",
                save_all=True,
                append_images=[second_image],
            )

        result = process_gallery(self.config)

        self.assertEqual(result.success_count, 1)
        self.assertEqual(result.error_count, 0)
        manifest = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        photos = manifest["photos"]
        self.assertEqual([photo["filename"] for photo in photos], ["stereo.jpg"])
        self.assertEqual(photos[0]["album"], "Bangladeş")
        self.assertEqual(photos[0]["relativePath"], "Bangladeş/stereo.jpg")
        image_path = self.public_folder / photos[0]["imagePath"].lstrip("/")
        with Image.open(image_path) as image:
            self.assertEqual(image.format, "WEBP")

    def test_failed_image_is_logged_and_excluded_from_metadata(self) -> None:
        self._save_image("good.jpg", "JPEG", (64, 32))
        invalid_path = self.source_folder / "broken.jpg"
        invalid_path.write_bytes(b"not an image")

        with self.assertLogs("gallery.image_processor", level="ERROR") as logs:
            result = process_gallery(self.config)

        self.assertEqual(result.success_count, 1)
        self.assertEqual(result.error_count, 1)
        self.assertEqual(result.failed_files, ("broken.jpg",))
        manifest = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(
            [photo["filename"] for photo in manifest["photos"]],
            ["good.jpg"],
        )
        self.assertIn("Could not process image broken.jpg", logs.output[0])

    def test_empty_source_does_not_publish_an_empty_manifest(self) -> None:
        with self.assertRaises(FileNotFoundError):
            process_gallery(self.config)
        self.assertFalse(self.metadata_path.exists())

    def test_r2_sync_skips_unchanged_images_and_removes_stale_keys(self) -> None:
        first_source = self._save_image("album/first.jpg", "JPEG", (64, 32))
        second_source = self._save_image("album/second.jpg", "JPEG", (64, 32))
        r2_client = FakeR2Client()
        r2_settings = R2Settings(
            account_id="account",
            access_key_id="key",
            secret_access_key="secret",
        )
        r2_config = ProcessorConfig(
            **{
                **self.config.__dict__,
                "r2": r2_settings,
            }
        )

        with patch(
            "sync.image_processor._create_r2_client",
            return_value=r2_client,
        ):
            first_result = process_gallery(r2_config)
            self.assertEqual(first_result.success_count, 2)
            self.assertEqual(len(r2_client.uploads), 4)
            self.assertTrue(
                all(
                    request["ContentType"] == "image/webp"
                    and request["CacheControl"]
                    == "public, max-age=31536000, immutable"
                    for request in r2_client.upload_options
                )
            )
            self.assertFalse(self.images_folder.exists())
            self.assertFalse(self.thumbnails_folder.exists())

            second_result = process_gallery(r2_config)
            self.assertEqual(second_result.success_count, 2)
            self.assertEqual(len(r2_client.uploads), 4)

            second_source.unlink()
            third_result = process_gallery(r2_config)

        self.assertEqual(third_result.success_count, 1)
        self.assertEqual(len(r2_client.objects), 2)
        self.assertTrue(all("first" not in key for key in r2_client.objects))

    def test_r2_sync_clears_managed_objects_for_empty_source(self) -> None:
        r2_client = FakeR2Client()
        r2_client.objects = {
            "images/old-photo.webp": b"image",
            "thumbnails/old-photo.webp": b"thumbnail",
            "unmanaged/keep.txt": b"keep",
        }
        r2_settings = R2Settings(
            account_id="account",
            access_key_id="key",
            secret_access_key="secret",
        )
        r2_config = ProcessorConfig(
            **{
                **self.config.__dict__,
                "r2": r2_settings,
            }
        )

        with patch(
            "sync.image_processor._create_r2_client",
            return_value=r2_client,
        ):
            result = process_gallery(r2_config)

        self.assertEqual(result.success_count, 0)
        self.assertEqual(
            json.loads(self.metadata_path.read_text(encoding="utf-8")),
            {"photos": [], "tags": []},
        )
        self.assertEqual(r2_client.objects, {"unmanaged/keep.txt": b"keep"})


if __name__ == "__main__":
    unittest.main()
