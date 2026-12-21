"""Score the factory on your own recording.

1. Run:  python -m clipfactory run my.mp3 --out out/
2. Write my-labels.txt with the moments you would clip, one per line, as start-end in m:ss or seconds:
       3:10-3:42   the story about the outage
       612-650
3. Run:  python -m clipfactory.label out/ my-labels.txt
   It prints which of your moments the factory found (IoU >= 0.3), its precision, and the clips it chose.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .evaluate import hits, iou, precision


def parse_time(s: str) -> float:
    s = s.strip()
    if ":" in s:
        parts = [float(p) for p in s.split(":")]
        t = 0.0
        for p in parts:
            t = t * 60 + p
        return t
    return float(s)


def parse_labels(text: str):
    out = []
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        m = re.match(r"^([\d:.]+)\s*-\s*([\d:.]+)\s*(.*)$", line)
        if not m:
            continue
        a, b = parse_time(m.group(1)), parse_time(m.group(2))
        if b <= a:
            raise ValueError(f"end before start: {line!r}")
        out.append({"start": a, "end": b, "note": m.group(3).strip()})
    return out


def report(clips, labels):
    found = hits(clips, labels)
    lines = []
    for lab, ok in zip(labels, found):
        best = max((iou(c, lab) for c in clips), default=0.0)
        lines.append(f"{'FOUND ' if ok else 'missed'} {lab['start']:7.1f}-{lab['end']:7.1f}s  best IoU {best:.2f}  {lab['note']}")
    lines.append(f"recall {sum(found)}/{len(labels)}, precision {precision(clips, labels):.2f}")
    return "\n".join(lines)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] in ("-h", "--help"):
        print("usage: python -m clipfactory.label <run out dir> <labels.txt>\n"
              "labels.txt: one moment per line, 'start-end note', times in seconds or m:ss, e.g. '1:05-1:40 the hot sauce story'")
        return 0 if argv[:1] in (["-h"], ["--help"]) else 2
    out_dir, labels_path = Path(argv[0]), Path(argv[1])
    clips = json.loads((out_dir / "clips" / "clips.json").read_text())
    print(report(clips, parse_labels(labels_path.read_text())))


if __name__ == "__main__":
    sys.exit(main())
