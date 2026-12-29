#!/usr/bin/env python3
"""Validate a primary picture track and write a shot report and optional SRT. Python 3.9+."""
import argparse
import csv
import json
import re
from fractions import Fraction
from pathlib import Path

REQUIRED = ("id", "in_frame", "out_frame", "kind", "source", "action", "check")
KINDS = {"host", "real", "ai", "code", "mixed"}


def read_catalog(path):
    if not path:
        return None
    records = {}
    with path.open(encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
                raise ValueError(f"index line {n}: missing id")
            if row["id"] in records:
                raise ValueError(f"index line {n}: duplicate id {row['id']}")
            records[row["id"]] = row
    return records


def timecode(frame, fps):
    ms = round(Fraction(frame * 1000, fps))
    minutes, ms = divmod(ms, 60000)
    h, m = divmod(minutes, 60)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def read_track(path, fps, index=None):
    if not 1 <= fps <= 240:
        raise ValueError("fps must be an integer in 1..240")
    shots, seen, cursor = [], set(), 0
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        names = reader.fieldnames or []
        if len(names) != len(set(names)) or set(REQUIRED) - set(names):
            raise ValueError("Use unique headers including " + ", ".join(REQUIRED))
        for raw in reader:
            n = reader.line_num
            def bad(msg):
                raise ValueError(f"{path.name} line {n}: {msg}")
            if None in raw or any(v is None for v in raw.values()):
                bad("wrong field count, quote commas and newlines")
            row = {k: v.strip() for k, v in raw.items()}
            for field in REQUIRED:
                if not row[field]:
                    bad(f"empty {field}")
            if row["id"] in seen:
                bad(f"duplicate shot id {row['id']}")
            seen.add(row["id"])
            if row["kind"] not in KINDS:
                bad("kind must be one of " + ", ".join(sorted(KINDS)))
            for key in ("in_frame", "out_frame"):
                if not re.fullmatch(r"[0-9]+", row[key]):
                    bad(f"{key} must be a nonnegative integer")
                row[key] = int(row[key])
            a, b = row["in_frame"], row["out_frame"]
            if a != cursor:
                bad(f"expected frame {cursor}, got {a} ({'gap' if a > cursor else 'overlap'})")
            if b <= a:
                bad("out_frame must exceed in_frame")
            if b >= 100 * 3600 * fps:
                bad("time exceeds two-digit SRT hours")
            row["refs"] = [v.strip() for v in row["source"].split("+")]
            for ref in row["refs"]:
                if not ref:
                    bad("empty source component")
                if index is not None and re.fullmatch(r"M[0-9]+", ref):
                    if ref not in index or index[ref].get("error"):
                        bad(f"unavailable catalog asset {ref}")
            row["caption"] = row.get("caption", "").replace("\\n", "\n").strip()
            if re.search(r"\n\s*\n|-->", row["caption"]):
                bad("captions cannot contain a blank line or a timecode arrow")
            row["start"], row["end"] = timecode(a, fps), timecode(b, fps)
            cursor = b
            shots.append(row)
    if not shots:
        raise ValueError("empty track")
    return shots


def escape_md(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", r"\|").replace("\n", "<br>")


def write_reports(shots, fps, out):
    out.mkdir(parents=True, exist_ok=False)
    length = shots[-1]["out_frame"]
    md = [f"# 镜头单 · {fps} fps · {length} 帧 · {length/fps:.3f} 秒", "",
          "| 镜号 | 入点 → 出点 | 类型 | 来源 | 画面 | 核对项 | 字幕 |",
          "|---|---|---|---|---|---|---|"]
    srt, warnings = [], []
    for r in shots:
        fields = [r["id"], r["start"] + " → " + r["end"], r["kind"], r["source"],
                  r["action"], r["check"], r["caption"]]
        md.append("| " + " | ".join(map(escape_md, fields)) + " |")
        if r["caption"]:
            srt.append(f"{len(srt)+1}\n{r['start']} --> {r['end']}\n{r['caption']}\n")
            lines = r["caption"].splitlines()
            if len(lines) > 2 or len("".join(lines))*fps > 8*(r["out_frame"]-r["in_frame"]):
                warnings.append(f"- {escape_md(r['id'])}　字幕超过两行或每秒 8 个字符，按实际语言复读检查。")
    if warnings:
        md += ["", "## 建议复查", ""] + warnings
    (out / "shots.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    if srt:
        (out / "captions.srt").write_text("\n".join(srt) + "\n", encoding="utf-8")
    print(f"{len(shots)} shots, {length} frames, {length/fps:.3f} s, {len(srt)} cues, {len(warnings)} warnings")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("--fps", type=int, required=True)
    p.add_argument("--index", type=Path)
    p.add_argument("--out", type=Path, required=True, help="new directory")
    args = p.parse_args()
    try:
        track = read_track(args.csv, args.fps, read_catalog(args.index))
        write_reports(track, args.fps, args.out)
    except (OSError, ValueError, csv.Error) as err:
        p.error(str(err))
