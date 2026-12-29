"""Synthetic fixtures only. Run from the repository root with python -m unittest discover -s tests."""
import csv
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills" / "ai-short-video"
sys.path.insert(0, str(SKILL / "scripts"))
import timeline

try:
    from PIL import Image
    import catalog
    import roughcut
except ImportError:
    Image = None


class TrackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)

    def altered(self, row, **changes):
        with (SKILL / "assets/shots.csv").open(encoding="utf-8", newline="") as f:
            data = list(csv.DictReader(f))
        data[row].update(changes)
        path = self.out / "track.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=data[0].keys())
            writer.writeheader()
            writer.writerows(data)
        return path

    def test_report_and_subtitle_boundaries(self):
        shots = timeline.read_track(SKILL / "assets/shots.csv", 30)
        self.assertEqual(shots[-1]["end"], "00:00:12,000")
        timeline.write_reports(shots, 30, self.out / "v1")
        cues = (self.out / "v1/captions.srt").read_text(encoding="utf-8").strip().split("\n\n")
        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[0].splitlines()[1], "00:00:01,500 --> 00:00:04,000")
        self.assertEqual(cues[1].splitlines()[1], "00:00:04,000 --> 00:00:07,000")
        with self.assertRaises(FileExistsError):
            timeline.write_reports(shots, 30, self.out / "v1")
        self.assertEqual(timeline.timecode(24*3600+2, 24), "01:00:00,083")

    def test_continuity(self):
        for change in (dict(in_frame=44), dict(in_frame=46), dict(out_frame=45),
                       dict(id="S01"), dict(kind="other"), dict(in_frame=-1),
                       dict(in_frame="45.0"), dict(caption="a\n\nb"), dict(action="")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                timeline.read_track(self.altered(1, **change), 30)

    def test_index_validation(self):
        items = {f"M{i:05d}": {} for i in range(1, 6)}
        timeline.read_track(self.altered(0, source="M00001+shape.svg"), 30, items)
        with self.assertRaises(ValueError):
            timeline.read_track(self.altered(0, source="M00001+M00400"), 30, items)
        items["M00002"] = {"error": "bad image"}
        with self.assertRaises(ValueError):
            timeline.read_track(self.altered(0), 30, items)

    def test_links_exist(self):
        import re
        for f in (SKILL.parents[1] / "README.md", *SKILL.rglob("*.md")):
            for link in re.findall(r"\]\(([^)]+)\)", f.read_text(encoding="utf-8")):
                if link.startswith("https://"):
                    continue
                self.assertTrue((f.parent / link.split("#")[0]).is_file(), f"{f.name}: {link}")


@unittest.skipUnless(Image is not None, "requires Pillow")
class AlbumTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.src = self.base / "input"
        self.src.mkdir()
        self.idx = self.base / "out"

    @staticmethod
    def jpg(color, orientation, stamp):
        image = Image.new("RGB", (640, 360), color)
        exif = Image.Exif()
        exif[274] = orientation
        exif[34665] = {36867: stamp}
        buf = io.BytesIO()
        image.save(buf, format="JPEG", exif=exif)
        return buf.getvalue()

    def test_zip_orientation_time_and_overwrite(self):
        data = self.jpg("blue", 6, "2024:04:02 05:06:07")
        (self.src / "a.jpg").write_bytes(data)
        with zipfile.ZipFile(self.src / "b.zip", "w") as z:
            z.writestr("folder/p.jpg", self.jpg("red", 1, "2024:01:02 05:06:07"))
            z.writestr("../../outside.jpg", b"ignored")
        self.assertEqual(catalog.run([self.src, self.src], self.idx), 0)
        rows = timeline.read_catalog(self.idx / "index.jsonl")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows["M00001"]["member"], "folder/p.jpg")
        self.assertEqual(rows["M00002"]["height"], 640)
        with Image.open(self.idx / rows["M00002"]["thumb"]) as thumb:
            self.assertLessEqual(thumb.height, 126)
            self.assertGreater(thumb.height, thumb.width)
            self.assertFalse(thumb.getexif())
        self.assertEqual((self.src / "a.jpg").read_bytes(), data)
        self.assertFalse((self.base / "outside.jpg").exists())
        with self.assertRaises(FileExistsError):
            catalog.run([self.src], self.idx)
        with self.assertRaises(ValueError):
            catalog.run([self.src], self.src / "recursive")

    def test_broken_media(self):
        (self.src / "bad.jpg").write_bytes(b"invalid")
        self.assertNotEqual(catalog.run([self.src], self.idx), 0)
        self.assertIn("error", timeline.read_catalog(self.idx / "index.jsonl")["M00001"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg with libx264")
    def test_preview_decodes(self):
        import argparse
        with zipfile.ZipFile(self.src / "one.zip", "w") as z:
            z.writestr("one.jpg", self.jpg("red", 8, "2024:01:02 05:06:07"))
        catalog.run([self.src], self.idx)
        path = self.base / "short.csv"
        path.write_text(",".join(timeline.REQUIRED) + "\nA,0,6,real,M00001,hold,check\n", encoding="utf-8")
        args = argparse.Namespace(out=self.base / "test.mp4", ffmpeg="ffmpeg", audio=None,
                                  fps=30, csv=path, index=self.idx / "index.jsonl", vertical=True)
        roughcut.render(args)
        result = subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-i",
            str(args.out), "-an", "-vf", "scale=9:16", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
        self.assertEqual(len(result), 9*16*3*6)
        with self.assertRaises(ValueError):
            roughcut.render(args)


if __name__ == "__main__":
    unittest.main()
