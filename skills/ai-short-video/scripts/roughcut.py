#!/usr/bin/env python3
"""Frame-accurate still-photo rhythm preview. Pillow and FFmpeg with libx264 required."""
import argparse
import csv
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from PIL import Image, ImageOps
from catalog import MAX_ZIP_MEMBER
from timeline import read_catalog, read_track


def frame_bytes(item, size):
    def decode(stream):
        with Image.open(stream) as image:
            image.draft("RGB", (min(size), min(size)))
            image = ImageOps.exif_transpose(image).convert("RGB")
            return ImageOps.pad(image, size, method=Image.Resampling.LANCZOS, color="#141413").tobytes()
    path = Path(item["source"])
    if "member_index" not in item:
        with path.open("rb") as f:
            return decode(f)
    with zipfile.ZipFile(path) as z:
        i = item["member_index"]
        if type(i) is not int or i < 0 or i >= len(z.infolist()):
            raise ValueError("invalid archive index")
        member = z.infolist()[i]
        if (member.filename != item["member"] or member.file_size > MAX_ZIP_MEMBER
                or member.flag_bits & 1):
            raise ValueError("archive changed, encrypted or oversized member")
        with z.open(member) as f:
            return decode(f)


def render(args):
    out = args.out.resolve()
    if args.out.is_symlink() or out.exists() or out.suffix.lower() != ".mp4":
        raise ValueError("use a fresh .mp4 output path")
    ffmpeg = shutil.which(args.ffmpeg)
    if not ffmpeg:
        raise ValueError("FFmpeg not found, pass --ffmpeg /path/to/ffmpeg")
    if args.audio and not args.audio.is_file():
        raise ValueError("missing local audio file")
    index = read_catalog(args.index)
    shots = read_track(args.csv, args.fps, index)
    for shot in shots:
        item = index.get(shot["source"], {})
        if len(shot["refs"]) != 1 or item.get("kind") != "photo" or item.get("error"):
            raise ValueError(f"{shot['id']}: preview requires exactly one indexed local photo")
    size = (720, 1280) if args.vertical else (1280, 720)
    seconds = shots[-1]["out_frame"] / args.fps
    cmd = [ffmpeg, "-nostdin", "-v", "error", "-n", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-framerate",
           str(args.fps), "-i", "pipe:0"]
    if args.audio:
        cmd += ["-i", str(args.audio.resolve()), "-map", "0:v:0", "-map", "1:a:0",
                "-af", f"asetpts=PTS-STARTPTS,apad,atrim=duration={seconds:.9f}",
                "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
    else:
        cmd += ["-an"]
    cmd += ["-map_metadata", "-1", "-map_chapters", "-1", "-c:v", "libx264", "-crf", "19",
            "-preset", "veryfast", "-vf", "scale=out_color_matrix=bt709,format=yuv420p",
            "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709",
            "-movflags", "+faststart"]
    out.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        temp = Path(d) / "preview.mp4"
        proc = subprocess.Popen(cmd + [str(temp)], stdin=subprocess.PIPE)
        try:
            with proc.stdin as pipe:
                for shot in shots:
                    frame = frame_bytes(index[shot["source"]], size)
                    for _ in range(shot["out_frame"] - shot["in_frame"]):
                        pipe.write(frame)
            if proc.wait():
                raise ValueError("FFmpeg could not encode the preview")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        # Exclusive creation, even if a file appeared while encoding.
        with temp.open("rb") as src, out.open("xb") as target:
            shutil.copyfileobj(src, target)
    print(f"{len(shots)} shots, {seconds:.3f} s, {size[0]}x{size[1]}: {out.name}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("--fps", type=int, required=True)
    p.add_argument("--index", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--audio", type=Path, help="one local mix, trimmed or padded to the picture track")
    p.add_argument("--vertical", action="store_true")
    p.add_argument("--ffmpeg", default="ffmpeg")
    try:
        render(p.parse_args())
    except (OSError, ValueError, KeyError, csv.Error, zipfile.BadZipFile) as err:
        p.error(str(err))
