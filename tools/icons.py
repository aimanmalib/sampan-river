"""Site icons (decision 0018): one vector mark drawn to a favicon ICO and an opaque touch icon.

Everything comes from config/site.json `icons`: the source SVG, the ICO sizes, the touch icon size and background,
the stamp file and the URL paths the page serves them from. ffmpeg's SVG decoder draws each size straight from the
vector (no downscaling), the ICO holds one PNG per size, and the touch icon is flattened onto the background so it
has no alpha. The stamp records the sha256 of the source, of the drawing settings and of every output.
Usage: python3 tools/icons.py            draw the icons and write the stamp
       python3 tools/icons.py --check    no ffmpeg; exit 1 when the stamp does not match
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
DRAWING_KEYS = ("source", "ico", "apple_touch")  # serve paths do not change the pictures


class IconError(ValueError):
    pass


def load(root):
    with open(os.path.join(root, "config", "site.json"), encoding="utf-8") as f:
        return json.load(f)["icons"]


def png_size(data):
    if not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        raise IconError("not a PNG")
    return struct.unpack(">II", data[16:24])


def pack_ico(pngs):
    """An ICO file holding each PNG as is (PNG entries are valid in ICO since Windows Vista and in every browser)."""
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = len(header) + 16 * len(pngs)
    entries, body = b"", b""
    for png in pngs:
        w, h = png_size(png)
        entries += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(png), offset + len(body))
        body += png
    return header + entries + body


def ico_sizes(data):
    count = struct.unpack("<HHH", data[:6])[2]
    sizes = []
    for i in range(count):
        size, offset = struct.unpack("<II", data[14 + 16 * i:22 + 16 * i])
        w, h = png_size(data[offset:offset + size])
        if w != h:
            raise IconError(f"ICO entry {i} is {w}x{h}, not square")
        sizes.append(w)
    return sizes


def png_cmd(svg, size, out):
    return ["ffmpeg", "-y", "-v", "error", "-width", str(size), "-height", str(size), "-i", svg,
            "-frames:v", "1", "-pix_fmt", "rgba", out]


def touch_cmd(cfg, svg, out):
    t = cfg["apple_touch"]
    size, colour = t["size"], "0x" + t["background"].lstrip("#")
    graph = f"color=c={colour}:s={size}x{size}[bg];[bg][0:v]overlay=0:0:format=auto,format=rgb24[out]"
    return ["ffmpeg", "-y", "-v", "error", "-width", str(size), "-height", str(size), "-i", svg,
            "-filter_complex", graph, "-map", "[out]", "-frames:v", "1", out]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def settings_sha(cfg):
    return sha(json.dumps({k: cfg[k] for k in DRAWING_KEYS}, sort_keys=True).encode("utf-8"))


def outputs(cfg):
    return [cfg["ico"]["out"], cfg["apple_touch"]["out"]]


def read(root, rel):
    with open(os.path.join(root, rel), "rb") as f:
        return f.read()


def check(root=ROOT):
    """Problems, empty when the stamp matches the source, the drawing settings and every output."""
    cfg = load(root)
    try:
        stamp = json.loads(read(root, cfg["stamp"]))
    except (OSError, ValueError):
        return [f"{cfg['stamp']} is missing or unreadable; run python3 tools/icons.py"]
    problems = []
    if stamp.get("source") != sha(read(root, cfg["source"])):
        problems.append(f"{cfg['source']} changed since the icons were drawn")
    if stamp.get("settings") != settings_sha(cfg):
        problems.append("icon settings changed since the icons were drawn")
    for rel in outputs(cfg):
        path = os.path.join(root, rel)
        if not os.path.isfile(path) or stamp.get("outputs", {}).get(rel) != sha(read(root, rel)):
            problems.append(f"{rel} is not the file the stamp records")
    return problems


def build(root=ROOT, run=subprocess.run):
    cfg = load(root)
    svg = os.path.join(root, cfg["source"])
    with tempfile.TemporaryDirectory() as tmp:
        pngs = []
        for size in cfg["ico"]["sizes"]:
            out = os.path.join(tmp, f"{size}.png")
            run(png_cmd(svg, size, out), check=True)
            with open(out, "rb") as f:
                pngs.append(f.read())
        ico = pack_ico(pngs)
        if ico_sizes(ico) != cfg["ico"]["sizes"]:
            raise IconError("ICO sizes differ from config")
        touch = os.path.join(root, cfg["apple_touch"]["out"])
        run(touch_cmd(cfg, svg, touch), check=True)
    with open(os.path.join(root, cfg["ico"]["out"]), "wb") as f:
        f.write(ico)
    data = read(root, cfg["apple_touch"]["out"])
    size = cfg["apple_touch"]["size"]
    if png_size(data) != (size, size) or data[25] != 2:
        raise IconError(f"{cfg['apple_touch']['out']} is not an opaque {size}x{size} PNG")
    stamp = {"source": sha(read(root, cfg["source"])), "settings": settings_sha(cfg),
             "outputs": {rel: sha(read(root, rel)) for rel in outputs(cfg)}}
    with open(os.path.join(root, cfg["stamp"]), "w", encoding="utf-8") as f:
        f.write(json.dumps(stamp, indent=2) + "\n")
    return outputs(cfg) + [cfg["stamp"]]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare the stamp only, without ffmpeg")
    args = ap.parse_args(argv)
    try:
        if args.check:
            problems = check()
            for p in problems:
                print(p, file=sys.stderr)
            return 1 if problems else 0
        for rel in build():
            print(rel, os.path.getsize(os.path.join(ROOT, rel)))
    except (IconError, subprocess.CalledProcessError) as e:
        print(f"icons stopped: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
