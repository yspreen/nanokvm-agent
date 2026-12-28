import json, os, tempfile, time, unittest
from pathlib import Path

from kvm.purge import purge


class Purge(unittest.TestCase):
    def test_only_old_images_go(self):
        root = Path(tempfile.mkdtemp())
        shots, cap = root / "p/s/tool-results", root / "kvm-document-x"
        shots.mkdir(parents=True), cap.mkdir()
        img = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD" * 999}}
        row = {"message": {"content": [{"type": "tool_result", "content": [img, {"type": "text", "text": "日本 keep"}]}]},
               "toolUseResult": [img],
               "read": {"type": "image", "file": {"base64": "QUJD" * 999, "type": "image/jpeg"}}}
        line = json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n"
        was = time.time() - 7200
        for name in ("old", "new"):
            for f in (shots / f"{name}.png", shots / f"{name}.txt", cap / f"{name}.png", root / f"p/{name}.jsonl"):
                f.write_text(line)
                if name == "old":
                    os.utime(f, (was, was))

        purge(root, root, dry=True)
        self.assertEqual(len([f for f in root.rglob("*") if f.is_file()]), 8)
        self.assertEqual((root / "p/old.jsonl").read_text(), line)

        purge(root, root)
        self.assertEqual(sorted(f.name for f in shots.iterdir()), ["new.png", "new.txt", "old.txt"])
        self.assertEqual([f.name for f in cap.iterdir()], ["new.png"])
        self.assertEqual((root / "p/new.jsonl").read_text(), line)
        got = json.loads((root / "p/old.jsonl").read_text())
        self.assertEqual(got["message"]["content"][0]["content"][1]["text"], "日本 keep")
        self.assertEqual(got["toolUseResult"][0]["type"], "text")
        self.assertEqual(got["read"]["file"], {"base64": "", "type": "image/jpeg"})
        self.assertAlmostEqual((root / "p/old.jsonl").stat().st_mtime, was, delta=1)
        self.assertFalse(list(root.rglob("*.purge")))


if __name__ == "__main__":
    unittest.main()
