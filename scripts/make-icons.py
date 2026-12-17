#!/usr/bin/env python3
"""Generates the HandCode icon set.

Draws the mark procedurally (rather than shipping opaque binaries) so it can be
reproduced and tweaked without a design tool.

The mark is a rounded square in the HandCode blue with a light "code chevron"
glyph, echoing the bracket-pair idea without copying any Microsoft artwork.

An "S" monogram sits in the lower-right corner of the chevron, so the icon
reads as "Learn with Sumit" while the chevron keeps the code identity. The
letter is set in the JetBrains Mono that HandCode already bundles for the
editor, so the icon and the editor share one typeface. A drawn fallback is
used when that font file is not next to the script, which keeps the script
runnable on its own.

Outputs (into --out-dir):
    code.png              1024x1024  master (Linux, macOS fallback)
    code_150x150.png      150x150    Windows installer / taskbar
    code_70x70.png        70x70      Windows installer
    code.ico              multi-size Windows icon
    code.icns             macOS icon set

Usage: python scripts/make-icons.py [--out-dir product/icons]
"""
from __future__ import annotations

import argparse
import math
import os
import struct

from PIL import Image, ImageDraw
from PIL import ImageFont

# HandCode palette.
BG_TOP = (56, 142, 222)
BG_BOTTOM = (30, 92, 168)
GLYPH = (255, 255, 255)
# The monogram disc sits on the blue mark, so it uses the deeper blue to stay
# readable behind the white "S".
DISC = (21, 69, 126)

MASTER = 1024

# The bundled coding font, used for the "S" monogram. It lives next to the
# theme extension, so the icon and the editor share one typeface.
FONT_CANDIDATES = (
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "overlay", "extensions", "handcode-theme", "media", "JetBrainsMono-Bold.ttf",
    ),
    "C:/Windows/Fonts/consolab.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
)


def rounded_rect_mask(size: int, radius_ratio: float) -> Image.Image:
    """Returns an 'L' mask with a rounded square of the given size."""
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    radius = int(size * radius_ratio)
    # iOS-style squircle is approximated by a rounded rectangle here.
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def draw_glyph(draw: ImageDraw.ImageDraw, size: int) -> None:
    """Draws a "< >" chevron pair with a slash between them."""
    unit = size / 1024.0
    stroke = max(2, int(72 * unit))
    cy = size / 2

    # Left chevron
    left_x = size * 0.30
    arm = size * 0.13
    draw.line(
        [(left_x, cy - arm), (left_x - arm * 0.85, cy), (left_x, cy + arm)],
        fill=GLYPH,
        width=stroke,
        joint="curve",
    )

    # Right chevron
    right_x = size * 0.70
    draw.line(
        [(right_x, cy - arm), (right_x + arm * 0.85, cy), (right_x, cy + arm)],
        fill=GLYPH,
        width=stroke,
        joint="curve",
    )

    # Slash
    draw.line(
        [(size * 0.545, cy - arm * 1.15), (size * 0.455, cy + arm * 1.15)],
        fill=GLYPH,
        width=stroke,
    )

    draw_monogram(draw, size)


def draw_monogram(draw: ImageDraw.ImageDraw, size: int) -> None:
    """Draws the "S" monogram in the lower-right of the chevron.

    The letter is set in the bundled coding font, so the icon and the editor use
    one typeface. It sits on a deep blue disc that both anchors the letter and
    hides the chevron strokes behind it.
    """
    # The disc anchors the monogram and hides the chevron strokes behind it.
    disc_r = size * 0.200
    disc_cx = size * 0.715
    disc_cy = size * 0.720
    draw.ellipse(
        [
            disc_cx - disc_r,
            disc_cy - disc_r,
            disc_cx + disc_r,
            disc_cy + disc_r,
        ],
        fill=DISC,
    )

    font = load_monogram_font(int(disc_r * 1.55))
    if font is None:
        return

    # The letter is centred on the disc. The anchor is the horizontal middle
    # of the glyph box, and the vertical middle is a quarter of the line height
    # above the baseline, which is where PIL puts the visual centre.
    draw.text(
        (disc_cx, disc_cy),
        "S",
        font=font,
        fill=GLYPH,
        anchor="mm",
    )


def load_monogram_font(size: int):
    """Loads the font for the monogram, or None when no font is available."""
    for candidate in FONT_CANDIDATES:
        if not os.path.exists(candidate):
            continue
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return None


def render_master(size: int = MASTER) -> Image.Image:
    """Renders the icon at the given square size."""
    # Vertical gradient background.
    grad = Image.new("RGB", (1, size))
    pixels = grad.load()
    for y in range(size):
        t = y / max(1, size - 1)
        pixels[0, y] = (
            int(BG_TOP[0] + (BG_BOTTOM[0] - BG_TOP[0]) * t),
            int(BG_TOP[1] + (BG_BOTTOM[1] - BG_TOP[1]) * t),
            int(BG_TOP[2] + (BG_BOTTOM[2] - BG_TOP[2]) * t),
        )
    image = grad.resize((size, size), Image.BILINEAR)

    draw = ImageDraw.Draw(image)
    draw_glyph(draw, size)

    # Round the corners.
    mask = rounded_rect_mask(size, 0.223)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(image, (0, 0), mask)
    return out


def write_png(image: Image.Image, path: str) -> None:
    image.save(path, "PNG")
    print(f"  {os.path.basename(path)}  {image.width}x{image.height}")


def write_ico(master: Image.Image, path: str) -> None:
    """Writes a multi-resolution .ico.

    Pillow cannot emit .ico from an arbitrary set of sizes directly, so each
    size is written to a temp PNG and the .ico is assembled by hand. This keeps
    the Windows installer, taskbar and Explorer all crisp.
    """
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = [master.resize((s, s), Image.LANCZOS) for s in sizes]

    entries = []
    image_data = []
    offset = 6 + 16 * len(images)

    for size, img in zip(sizes, images):
        # ICO stores PNG data directly (Vista+ understands PNG-compressed entries
        # at every size), so each entry is just a PNG blob.
        import io

        bio = io.BytesIO()
        img.save(bio, format="PNG")
        data = bio.getvalue()
        entries.append((size, size, len(data), offset))
        image_data.append(data)
        offset += len(data)

    with open(path, "wb") as f:
        f.write(struct.pack("<HHH", 0, 1, len(images)))
        for w, h, length, off in entries:
            # The ICO directory stores width/height as a single byte; 256 is
            # encoded as 0.
            f.write(struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, length, off))
        for data in image_data:
            f.write(data)
    print(f"  {os.path.basename(path)}  {len(images)} sizes")


def write_icns(master: Image.Image, path: str) -> None:
    """Writes a macOS .icns containing PNG-encoded entries."""
    import io

    # (icns type, pixel size) pairs macOS expects.
    entries = [
        (b"icp4", 16),
        (b"icp5", 32),
        (b"icp6", 64),
        (b"ic07", 128),
        (b"ic08", 256),
        (b"ic09", 512),
        (b"ic10", 1024),
    ]

    chunks = []
    payload_bytes = 0
    for icns_type, px in entries:
        img = master.resize((px, px), Image.LANCZOS)
        bio = io.BytesIO()
        img.save(bio, format="PNG")
        png = bio.getvalue()
        chunks.append(icns_type + struct.pack(">I", len(png) + 8) + png)
        payload_bytes += len(chunks[-1])

    with open(path, "wb") as f:
        f.write(b"icns")
        # The header length is the total file size in bytes, not the chunk
        # count. Writing the chunk count here makes readers stop after the
        # first entry (Pillow then only reports the 16x16 size).
        f.write(struct.pack(">I", payload_bytes + 8))
        for chunk in chunks:
            f.write(chunk)
    print(f"  {os.path.basename(path)}  {len(entries)} sizes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "product", "icons"),
    )
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    master = render_master()

    print("Writing HandCode icons:")
    write_png(master, os.path.join(args.out_dir, "code.png"))
    write_png(master.resize((150, 150), Image.LANCZOS), os.path.join(args.out_dir, "code_150x150.png"))
    write_png(master.resize((70, 70), Image.LANCZOS), os.path.join(args.out_dir, "code_70x70.png"))
    write_ico(master, os.path.join(args.out_dir, "code.ico"))
    write_icns(master, os.path.join(args.out_dir, "code.icns"))

    print(f"Done -> {args.out_dir}")


if __name__ == "__main__":
    main()
