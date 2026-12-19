from pathlib import Path
from threading import Event
from unittest import TestCase
from unittest.mock import patch
import json
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import engine
import studio
from coverage_ranges import merge_ranges, summary
from setup_models import install

SOURCE = ROOT / "data" / "exemple.mp4"


class CoverageTest(TestCase):
    def test_overlaps_and_adjacent_ranges(self):
        self.assertEqual(merge_ranges([[40, 60], [0, 30], [25, 40]], 100), [[0, 60]])

    def test_no_double_counting(self):
        self.assertEqual(
            summary([[5, 30], [9, 15], [40, 80]], 90),
            {"seconds": 65, "gaps": [[0, 5], [30, 40], [80, 90]]},
        )

    def test_partial_scan_keeps_unscanned_tail(self):
        self.assertEqual(summary([[0, 60]], 3300)["gaps"], [[60, 3300]])

    def test_bad_intervals(self):
        for invalid in [[-1, 1], [0, 33], [1, 1], [2, float("nan")], [1]]:
            with self.assertRaises(ValueError):
                merge_ranges([invalid], 15)

    def test_download_mismatch_keeps_existing_dictionary(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch("setup_models.urlopen") as request,
        ):
            target = Path(td) / "fra.traineddata"
            target.write_bytes(b"old")
            request.return_value.__enter__.return_value.read.return_value = b"bad"
            with self.assertRaises(ValueError):
                install("fra", Path(td))
            self.assertEqual(target.read_bytes(), b"old")


class LocalTest(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.enterContext(patch.object(studio, "HOME", self.folder))
        self.enterContext(patch.object(studio, "engine", engine, create=True))
        studio.cancel.clear()
        studio.openvideo(SOURCE)
        self.info = studio.project["video"]
        self.state = studio.statefile(self.info)
        self.mask = {
            "kind": "Zone",
            "start": 0,
            "end": 15,
            "box": [0, 0, 200, 120],
            "auto": False,
        }

    def test_legacy_state_and_privacy(self):
        self.state.write_text(json.dumps({"items": [self.mask], "scanned": [1, 4]}))
        studio.openvideo(SOURCE)
        self.assertEqual(studio.snapshot()["coverage"]["seconds"], 3)
        studio.persist()
        data = self.state.read_text()
        self.assertNotIn("exemple.mp4", data)
        self.assertNotIn("video", json.loads(data))

    def test_write_failure_restores_state(self):
        with (
            patch.object(studio, "persist", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            studio.commit_state({"items": [self.mask]})
        self.assertEqual(studio.project["items"], [])

    def test_partial_rescan_preserves_manual_and_unaffected_auto_masks(self):
        studio.project["items"] = [self.mask, dict(self.mask, auto=True)]
        with patch.object(engine, "scan", return_value=[]):
            studio.worker("scan", {"start": 3, "end": 9}, None)
        self.assertIn(self.mask, studio.project["items"])
        self.assertEqual(
            [(m["start"], m["end"]) for m in studio.project["items"] if m["auto"]],
            [(0, 3), (9, 15)],
        )
        self.assertEqual(studio.snapshot()["coverage"]["gaps"], [[0, 3], [9, 15]])

    def test_cancel_records_no_coverage(self):
        with patch.object(engine, "scan", side_effect=engine.Stop):
            studio.worker("scan", {"start": 0, "end": 15}, None)
        self.assertEqual(studio.job["state"], "stopped")
        self.assertEqual(studio.snapshot()["coverage"]["seconds"], 0)

    def test_invalid_rectangles(self):
        for box in [[-1, 2, 3, 4], [1, 2, 1, 4], [1, 2, 9000, 20]]:
            with self.assertRaises(ValueError):
                engine.validate([dict(self.mask, box=box)], self.info)

    def test_ocr_finds_demo_table_and_contact(self):
        hits = engine.scan(
            SOURCE, self.info, {"step": 0.5, "faces": True}, Event(), lambda *args: None
        )
        self.assertTrue(
            any(h["kind"] == "Tableau" and h["start"] <= 5 <= h["end"] for h in hits)
        )
        self.assertTrue(
            any(
                h["kind"] in {"E-mail", "Identité", "N° / CIN"}
                and h["start"] <= 10 <= h["end"]
                for h in hits
            )
        )

    def export(self, opts, items, cancel=None):
        out = self.folder / "new.mp4"
        engine.export(
            SOURCE, out, self.info, items, opts, cancel or Event(), lambda *args: None
        )
        return out

    def test_mask_pixels_audio_and_original(self):
        result = self.export({}, [self.mask])
        self.assertEqual(engine.fingerprint(SOURCE), self.info["key"])
        self.assertTrue(engine.probe(result)["audio"])
        with engine.source(result) as (container, stream):
            frame = next(container.decode(video=0)).to_ndarray(format="gray")
            self.assertLess(frame[8:100, 8:190].max(), 35)
            self.assertGreater(frame[120:, :].max(), 80)
        with self.assertRaises(ValueError):
            self.export({}, [self.mask])

    def test_remove_sound(self):
        self.assertFalse(engine.probe(self.export({"silent": True}, []))["audio"])

    def test_cancel_does_not_leave_partial_files(self):
        stop = Event()
        stop.set()
        with self.assertRaises(engine.Stop):
            self.export({}, [self.mask], stop)
        self.assertEqual(list(self.folder.iterdir()), [])
