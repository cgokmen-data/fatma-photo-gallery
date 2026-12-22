import json
import tempfile
import unittest
from pathlib import Path

from sync.tagging import load_tag_rules


class TagRuleTests(unittest.TestCase):
    def test_creates_empty_example_when_tag_rules_file_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "tags.json"

            rules = load_tag_rules(path)

            self.assertEqual(rules, {"by_folder": {}, "by_file": {}})
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8")),
                {"by_folder": {}, "by_file": {}},
            )


if __name__ == "__main__":
    unittest.main()
