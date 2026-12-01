import tempfile
import unittest
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from training.parquet_shower import (
    build_filter,
    dataset_summary,
    open_parquet,
    parse_columns,
    take_rows,
)


class ParquetShowerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "rows.parquet"
        pq.write_table(pa.Table.from_pylist([
            {
                "row_id": "a", "game_id": "g1", "split": "train",
                "candidate": "5m", "genbutsu": False,
                "label_can_ron_candidate": 1,
            },
            {
                "row_id": "b", "game_id": "g2", "split": "test",
                "candidate": "E", "genbutsu": True,
                "label_can_ron_candidate": 0,
            },
        ]), self.path)

    def tearDown(self):
        self.temporary.cleanup()

    def test_filter_and_limit(self):
        dataset = open_parquet(self.path)
        expression = build_filter(
            dataset, split="train", label=1, game_id=None, row_id=None
        )
        rows = take_rows(
            dataset,
            columns=["row_id", "candidate", "label_can_ron_candidate"],
            filter_expression=expression,
            limit=1,
        )
        self.assertEqual(rows, [{
            "row_id": "a",
            "candidate": "5m",
            "label_can_ron_candidate": 1,
        }])

    def test_summary_and_column_validation(self):
        dataset = open_parquet(self.path)
        summary = dataset_summary(dataset)
        self.assertEqual(summary["rows"], 2)
        self.assertEqual(summary["games"], 2)
        self.assertEqual(summary["counts"]["label:1"], 1)
        self.assertEqual(parse_columns("candidate,row_id", dataset.schema.names),
                         ["candidate", "row_id"])
        with self.assertRaisesRegex(ValueError, "unknown columns"):
            parse_columns("missing", dataset.schema.names)


if __name__ == "__main__":
    unittest.main()

