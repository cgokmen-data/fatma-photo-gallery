import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from sync import sync
from sync.image_processor import ProcessingResult


class SyncCommandTests(unittest.TestCase):
    def test_runs_processor_and_prints_processed_photo_count(self) -> None:
        output = io.StringIO()
        config_path = Path("sync/config.local.json")
        with (
            patch("sync.sync.load_config") as load_config,
            patch(
                "sync.sync.process_gallery",
                return_value=ProcessingResult(success_count=3, failed_files=()),
            ) as process,
            redirect_stdout(output),
        ):
            result = sync.main(["--config", str(config_path)])

        self.assertEqual(result, 0)
        load_config.assert_called_once_with(config_path)
        process.assert_called_once_with(
            load_config.return_value,
            rebuild_cache=False,
        )
        self.assertEqual(
            output.getvalue(),
            "Başarı sayısı: 3\nHata sayısı: 0\n",
        )

    def test_reports_counts_and_failed_files(self) -> None:
        output = io.StringIO()
        with (
            patch("sync.sync.load_config"),
            patch(
                "sync.sync.process_gallery",
                return_value=ProcessingResult(
                    success_count=2,
                    failed_files=("broken.jpg", "nested/unreadable.png"),
                ),
            ),
            redirect_stdout(output),
        ):
            result = sync.main([])

        self.assertEqual(result, 1)
        self.assertEqual(
            output.getvalue(),
            "Başarı sayısı: 2\n"
            "Hata sayısı: 2\n"
            "Hata veren dosyalar:\n"
            "- broken.jpg\n"
            "- nested/unreadable.png\n",
        )

    def test_passes_rebuild_cache_flag_to_processor(self) -> None:
        with (
            patch("sync.sync.load_config") as load_config,
            patch(
                "sync.sync.process_gallery",
                return_value=ProcessingResult(success_count=0, failed_files=()),
            ) as process,
            redirect_stdout(io.StringIO()),
        ):
            result = sync.main(["--rebuild-cache"])

        self.assertEqual(result, 0)
        process.assert_called_once_with(
            load_config.return_value,
            rebuild_cache=True,
        )


if __name__ == "__main__":
    unittest.main()
