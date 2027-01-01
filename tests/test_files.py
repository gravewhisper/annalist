import os
import tempfile
import threading
import unittest
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from annalist.build import digest
from annalist.files import read_json, write_atomic, write_json


class WriteAtomicTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "cache" / "reply.json"

    def tearDown(self):
        self.tmp.cleanup()

    def names(self):
        return [p.name for p in self.path.parent.iterdir()]

    def test_two_threads_can_save_the_same_file_at_once(self):
        both_written, replace = threading.Barrier(2, timeout=10), os.replace

        def replace_once_both_are_written(source, target):
            both_written.wait()
            replace(source, target)

        with mock.patch("annalist.files.os.replace", replace_once_both_are_written), ThreadPoolExecutor(2) as pool:
            for saved in [pool.submit(write_json, self.path, {"reply": n}) for n in (1, 2)]:
                saved.result()
        self.assertIn(read_json(self.path, None), ({"reply": 1}, {"reply": 2}))
        self.assertEqual(self.names(), ["reply.json"])

    def test_a_save_that_fails_keeps_the_old_file_and_leaves_nothing_behind(self):
        write_atomic(self.path, "old")
        with mock.patch("annalist.files.os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            write_atomic(self.path, "new")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "old")
        self.assertEqual(self.names(), ["reply.json"])

    def test_a_file_left_by_a_killed_save_changes_no_stage(self):
        root = Path(self.tmp.name)
        write_json(root / "state" / "0001.json", {})
        run, stage = Namespace(workdir=root, last=1), Namespace(name="resolve", inputs=("state",))
        before = digest(run, stage)
        (root / "state" / "0002.json.77-5.tmp").write_text("{", encoding="utf-8")
        self.assertEqual(digest(run, stage), before)


if __name__ == "__main__":
    unittest.main()
