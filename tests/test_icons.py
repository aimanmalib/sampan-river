"""Site icons (decision 0018), offline: the ICO container, the committed files against config and stamp,
and the mark."""
import json
import os
import re
import shutil
import struct
import tempfile
import unittest
import zlib

from tools import icons

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fake_png(width, height, colour_type=6):
    """Signature and an IHDR chunk: enough for the size and colour readers."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr
            + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr)))


def read(rel, root=ROOT):
    with open(os.path.join(root, rel), "rb") as f:
        return f.read()


def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class PackIcoTest(unittest.TestCase):
    def test_two_pngs_make_a_valid_icon_directory(self):
        pngs = [fake_png(32, 32), fake_png(48, 48)]
        data = icons.pack_ico(pngs)
        self.assertEqual(struct.unpack("<HHH", data[:6]), (0, 1, 2))
        for i, png in enumerate(pngs):
            w, h, colours, _, planes, bpp, size, offset = struct.unpack("<BBBBHHII", data[6 + 16 * i:22 + 16 * i])
            self.assertEqual((w, h, colours, planes, bpp, size), ((32, 48)[i], (32, 48)[i], 0, 1, 32, len(png)))
            self.assertEqual(data[offset:offset + size], png)

    def test_256_is_written_as_zero(self):
        data = icons.pack_ico([fake_png(256, 256)])
        self.assertEqual(data[6:8], b"\x00\x00")

    def test_non_png_is_refused(self):
        with self.assertRaises(icons.IconError):
            icons.pack_ico([b"not a png"])


class CommittedIconsTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "config", "site.json"), encoding="utf-8") as f:
            self.cfg = json.load(f)["icons"]

    def test_stamp_matches_source_settings_and_outputs(self):
        self.assertEqual(icons.check(ROOT), [])

    def test_ico_holds_one_png_per_configured_size(self):
        self.assertEqual(icons.ico_sizes(read(self.cfg["ico"]["out"])), self.cfg["ico"]["sizes"])

    def test_touch_icon_is_opaque_at_the_configured_size(self):
        data = read(self.cfg["apple_touch"]["out"])
        size = self.cfg["apple_touch"]["size"]
        self.assertEqual(icons.png_size(data), (size, size))
        self.assertEqual(data[25], 2, "colour type 2 = RGB, no alpha")

    def test_mark_is_self_contained(self):
        svg = read(self.cfg["source"]).decode("utf-8")
        self.assertNotIn("<script", svg)
        self.assertNotRegex(svg, r'href="(https?:)?//')
        self.assertNotIn("<text", svg)
        self.assertNotIn("font", svg)

    def test_boat_and_coin_stand_out_from_the_ground(self):
        svg = read(self.cfg["source"]).decode("utf-8")
        ground = re.search(r'<rect[^>]*fill="(#[0-9a-f]{6})"', svg).group(1)
        boat = re.search(r'<g id="boat">(.*?)</g>', svg, re.S).group(1)
        coin = re.search(r'<g id="coin">\s*<circle[^>]*fill="(#[0-9a-f]{6})"', svg).group(1)
        fills = re.findall(r'fill="(#[0-9a-f]{6})"', boat) + [coin]
        self.assertTrue(fills)
        for fill in fills:
            self.assertGreaterEqual(contrast(fill, ground), 3, fill)


class StaleIconsTest(unittest.TestCase):
    """A copy of the inputs and outputs: changing one without running the tool is caught."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="icons-test-")
        shutil.copytree(os.path.join(ROOT, "brand"), os.path.join(self.root, "brand"))
        os.makedirs(os.path.join(self.root, "config"))
        shutil.copy(os.path.join(ROOT, "config", "site.json"), os.path.join(self.root, "config", "site.json"))
        with open(os.path.join(ROOT, "config", "site.json"), encoding="utf-8") as f:
            self.cfg = json.load(f)

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_copy_passes(self):
        self.assertEqual(icons.check(self.root), [])

    def test_changed_mark_is_caught(self):
        path = os.path.join(self.root, self.cfg["icons"]["source"])
        with open(path, encoding="utf-8") as f:
            svg = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(svg.replace("#b07a1f", "#b07a20", 1))
        self.assertIn(f"{self.cfg['icons']['source']} changed since the icons were drawn", icons.check(self.root))

    def test_output_replaced_by_hand_is_caught(self):
        out = self.cfg["icons"]["apple_touch"]["out"]
        with open(os.path.join(self.root, out), "ab") as f:
            f.write(b"\0")
        self.assertIn(f"{out} is not the file the stamp records", icons.check(self.root))

    def test_changed_settings_are_caught(self):
        self.cfg["icons"]["apple_touch"]["background"] = "#000000"
        with open(os.path.join(self.root, "config", "site.json"), "w", encoding="utf-8") as f:
            json.dump(self.cfg, f)
        self.assertIn("icon settings changed since the icons were drawn", icons.check(self.root))

    def test_serve_paths_are_not_part_of_the_drawing(self):
        self.cfg["icons"]["serve"] = {"/icons/favicon.ico": self.cfg["icons"]["ico"]["out"]}
        with open(os.path.join(self.root, "config", "site.json"), "w", encoding="utf-8") as f:
            json.dump(self.cfg, f)
        self.assertEqual(icons.check(self.root), [])


class DrawCommandTest(unittest.TestCase):
    def test_sizes_and_background_come_from_config(self):
        cfg = {"source": "brand/x.svg", "ico": {"out": "a.ico", "sizes": [16]},
               "apple_touch": {"out": "b.png", "size": 120, "background": "#123456"}}
        png = icons.png_cmd("/r/brand/x.svg", 16, "/t/16.png")
        self.assertIn("-width", png)
        self.assertEqual(png[png.index("-width") + 1], "16")
        touch = icons.touch_cmd(cfg, "/r/brand/x.svg", "/t/t.png")
        self.assertIn("color=c=0x123456:s=120x120", " ".join(touch))
        self.assertIn("format=rgb24", " ".join(touch))


if __name__ == "__main__":
    unittest.main()
