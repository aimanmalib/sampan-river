# 0018: Site icons

Date: 2026-12-03. Status: accepted.

## Context
The page had no icon: `/favicon.ico` answered 404 and the head had no `<link rel="icon">`, so browser tabs,
bookmarks and a phone home screen showed a blank square. The README emblem `brand/river-rower.jpg` is a photo of
the paper rower; at 32 px it turns into a brown smudge, so it cannot be the icon as it is.

## Decision
- One hand-drawn vector mark, `brand/favicon.svg` (viewBox 64 x 64): the folded paper boat from the film with the
  brass coin riding in its bow, on a rounded square in the page's ink `#1b1a17` (the banner and `theme-color`).
  The sail and hull use the film palette from `site/style.css` (`--cream`, `--paper`, `--paper-deep`), the coin
  `--brass` with a `--brass-ink` ring. No text, no fonts, no scripts, no external references, no image model.
- `tools/icons.py` draws everything from that one file with ffmpeg's SVG decoder, each size straight from the
  vector: `brand/favicon.ico` holds a 32 and a 48 px PNG, `brand/apple-touch-icon.png` is 180 px, flattened onto
  the ink so it has no alpha (iOS fills transparent pixels with black). The ICO is a plain PNG-in-ICO container
  written by the tool, so no new dependency is needed.
- Paths, sizes, the touch background and the stamp file are the `icons` block in `config/site.json`.
  `brand/icons.json` holds the sha256 of the source, of the drawing settings and of each output; the tests fail
  when the mark changes without running the tool or an output is replaced by hand. `serve` paths are not part of
  the stamp because they do not change the pictures.
- `tools/site.py` copies each `icons.serve` file to its URL path at the site root and fills three head links in
  `site/index.html` (ICO with its sizes, SVG, touch icon), each `href` carrying `?v=` and a hash of the file so a
  cached icon is replaced when it changes. A missing icon file stops the build. Both languages get the same links;
  the page body does not change.
- The share images stay as decided in 0014: `og:image` remains the 1080 x 1350 portrait image and `twitter:image`
  the landscape thumbnail. The icon is a separate file and does not replace either.

## Read in the images (2026-12-03)
- 32 px, enlarged 8 times: an ink square with a pale paper boat across the lower half, a cream sail rising from
  its middle and a brass coin to the right of the sail, sitting into the hull. The three shapes are distinct.
  A first draft drew an ink line down the centre of sail and hull; at 32 px it read as a mast or a cross, so only
  the line where the sail meets the hull is kept.
- 48 px: as at 32 px, the coin ring is visible.
- 180 px: the same mark, full bleed, no transparent corners.
- Contrast against the ink ground: sail 16.4:1, hull 14.6:1, hull fold 12.4:1, coin 4.7:1 (all above the 3:1
  asked of graphics).

## Regenerate
`python3 tools/icons.py` after changing `brand/favicon.svg` or the `icons` settings, then commit the SVG, both
outputs and the stamp together. `python3 tools/icons.py --check` compares the stamp without ffmpeg.

## Way back
Remove the three icon links from the head of `site/index.html` and the `serve_icons` call in `tools/site.py`
(or revert the commit), then rebuild; or roll the page back to the previous tag.
