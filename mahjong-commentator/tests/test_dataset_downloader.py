import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


DATASET_MAIN = Path(__file__).resolve().parents[2] / "datasets" / "main.py"


def load_downloader():
    spec = importlib.util.spec_from_file_location("raw_dataset_downloader", DATASET_MAIN)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class RawDownloaderTests(unittest.TestCase):
    def test_saves_one_complete_jsonl_file_per_game(self):
        module = load_downloader()
        games = [
            {
                "game_id": "2026/test:one",
                "events": "\n".join([
                    json.dumps({"type": "start_game"}),
                    json.dumps({"type": "end_game"}),
                ]),
            },
            {
                "game_id": "second",
                "events": json.dumps({"type": "start_game"}),
            },
        ]
        with tempfile.TemporaryDirectory() as temporary:
            with patch.object(module, "load_dataset", return_value=iter(games)):
                result = module.save_raw_games(temporary, max_games=1)
            self.assertEqual(result["games_written"], 1)
            files = [
                path for path in Path(temporary).glob("*.jsonl")
                if path.name != "download_manifest.jsonl"
            ]
            self.assertEqual(len(files), 1)
            self.assertEqual(files[0].name, "2026_test_one.jsonl")
            events = [
                json.loads(line)
                for line in files[0].read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(
                [event["type"] for event in events],
                ["start_game", "end_game"],
            )
            metadata = json.loads(
                (Path(temporary) / "download_metadata.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(metadata["games_written"], 1)
            manifest = json.loads(
                (Path(temporary) / "download_manifest.jsonl").read_text(
                    encoding="utf-8"
                ).strip()
            )
            self.assertEqual(manifest["game_id"], "2026/test:one")
            self.assertEqual(manifest["file"], "2026_test_one.jsonl")
            with self.assertRaises(FileExistsError):
                module.save_raw_games(temporary, max_games=1)


if __name__ == "__main__":
    unittest.main()
