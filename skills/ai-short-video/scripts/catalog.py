#!/usr/bin/env python3
"""Build private photo contact sheets and a local media index. Never extract ZIP paths."""
import argparse
import json
import sys
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

PHOTO = {".jpg", ".jpeg", ".png", ".webp", ".tiff", ".tif", ".bmp", ".avif", ".heic"}
VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".mts"}
AUDIO = {".aac", ".wav", ".m4a", ".mp3", ".aiff", ".flac", ".ogg"}
MAX_ZIP_MEMBER = 128 * 1024 * 1024
CELL = (240, 155)
COLS, ROWS = 6, 8


def describe(handle, row, path):
    with Image.open(handle) as im:
        exif = im.getexif()
        rotated = exif.get(274, 1) in (5, 6, 7, 8)
        row["width"], row["height"] = im.size[::-1] if rotated else im.size
        taken = exif.get_ifd(34665).get(36867)
        if taken:
            try:
                row["shot_local"] = datetime.strptime(str(taken).strip("\0 "),
                                                      "%Y:%m:%d %H:%M:%S").isoformat()
            except ValueError:
                row["warning"] = "unreadable DateTimeOriginal"
        im.draft("RGB", (240, 128))
        im.thumbnail((126, 232) if rotated else (232, 126), Image.Resampling.BILINEAR)
        preview = ImageOps.exif_transpose(im).convert("RGB")
        preview.info.clear()
        preview.save(path, quality=89)
        row["thumb"] = "thumbs/" + path.name


def photo(row, opener, out, rows):
    dest = out / "thumbs" / f"p{len(rows)+1:06d}.jpg"
    try:
        with opener() as handle:
            describe(handle, row, dest)
    except (OSError, ValueError, SyntaxError, TypeError, RuntimeError, UnidentifiedImageError,
            Image.DecompressionBombError, zipfile.BadZipFile) as err:
        row["error"] = f"{type(err).__name__}: {err}"
    rows.append(row)


def hidden(parts):
    return any(x.startswith(".") or x == "__MACOSX" for x in parts)


def scan_archive(path, out, rows):
    try:
        with zipfile.ZipFile(path) as z:
            for i, member in enumerate(z.infolist()):
                inner = Path(member.filename)
                if member.is_dir() or hidden(inner.parts) or inner.suffix.lower() not in PHOTO:
                    continue
                row = dict(kind="photo", source=str(path), member=member.filename, member_index=i)
                if member.flag_bits & 1 or member.file_size > MAX_ZIP_MEMBER:
                    rows.append(dict(row, error="encrypted or larger than 128 MiB"))
                else:
                    photo(row, lambda: z.open(member), out, rows)
    except (OSError, zipfile.BadZipFile) as err:
        rows.append(dict(kind="archive", source=str(path), error=str(err)))


def files(inputs):
    seen = set()
    for root in inputs:
        paths = sorted(root.rglob("*")) if root.is_dir() else [root]
        for p in paths:
            if p.is_symlink() or not p.is_file() or p.name.startswith("."):
                continue
            if root.is_dir() and hidden(p.relative_to(root).parts):
                continue
            path = p.resolve()
            if path not in seen:
                seen.add(path)
                yield path


def export(rows, out):
    rows.sort(key=lambda r: (r.get("shot_local", "~"), r["source"], r.get("member", "")))
    npage = COLS * ROWS
    font = ImageFont.load_default(size=14)
    w, h = CELL
    with (out / "index.jsonl").open("x", encoding="utf-8") as f:
        for n, row in enumerate(rows):
            row.update(id=f"M{n+1:05d}", sheet=f"sheet-{n//npage+1:03d}.jpg")
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            if n % npage == 0:
                height = min(ROWS, (len(rows)-n+COLS-1)//COLS) * h
                board = Image.new("RGB", (w * COLS, height), "#171719")
                pen = ImageDraw.Draw(board)
            x, y = n % COLS * w, (n % npage // COLS) * h
            if "thumb" in row:
                with Image.open(out / row["thumb"]) as img:
                    board.paste(img, (x+(w-img.width)//2, y+(128-img.height)//2))
            else:
                pen.text((x+8, y+44), "CHECK" if "error" in row else row["kind"].upper(), "#fdba74", font)
            stamp = row.get("shot_local", "").replace("T", " ")
            pen.text((x+8, y+129), f"{row['id']}   {stamp}", "#ebebe9", font)
            if n % npage == npage - 1 or n + 1 == len(rows):
                board.save(out / row["sheet"], quality=90)


def run(inputs, out):
    target = out.resolve()
    for root in inputs:
        if not root.exists() or root.is_symlink():
            raise ValueError(f"choose an existing file or directory, not a symlink: {root}")
        if root.is_dir() and (target == root.resolve() or root.resolve() in target.parents):
            raise ValueError("choose output outside the input tree")
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    (out / "thumbs").mkdir()
    rows = []
    for path in files(inputs):
        suffix = path.suffix.lower()
        if suffix == ".zip":
            scan_archive(path, out, rows)
        elif suffix in PHOTO:
            photo(dict(kind="photo", source=str(path)), lambda: path.open("rb"), out, rows)
        elif suffix in VIDEO | AUDIO:
            rows.append(dict(kind="video" if suffix in VIDEO else "audio", source=str(path)))
    export(rows, out)
    errors = sum("error" in r for r in rows)
    print(json.dumps(dict(count=len(rows), types=Counter(r["kind"] for r in rows),
                          dated=sum("shot_local" in r for r in rows), errors=errors)))
    return 2 if errors or not rows else 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", nargs="+", type=Path)
    p.add_argument("--out", required=True, type=Path, help="new private directory outside the input tree")
    args = p.parse_args()
    try:
        sys.exit(run(args.inputs, args.out))
    except (OSError, ValueError) as exc:
        p.error(str(exc))
