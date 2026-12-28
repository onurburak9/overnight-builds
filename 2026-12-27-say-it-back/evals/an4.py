"""AN4 (CMU Census database, 1991): real people spelling names and reading numbers. See LICENSE-AN4."""
import re, os, zlib
import numpy as np
from sayback.spoken import parse
ROOT = os.environ.get("AN4", "/tmp/an4/an4")
CMD = {"ERASE", "RUBOUT", "ENTER", "GO", "HELP", "NO", "YES", "REPEAT", "START", "STOP"}
MONTHS = set("JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER".split())

def load():
    out = []
    for split in ("train", "test"):
        ids = {l.strip().split("/")[-1]: l.strip() for l in open(f"{ROOT}/etc/an4_{split}.fileids")}
        for l in open(f"{ROOT}/etc/an4_{split}.transcription"):
            m = re.match(r"(?:<s> )?(.*?)(?: </s>)? \((.*)\)", l.strip())
            words, uid = m[1].split(), m[2]
            spk = uid.split("-")[1]
            cmd = words[0] if words[0] in CMD else ""
            body = words[1:] if cmd else words
            if any(w in MONTHS or w.endswith("TH") or w in ("FIRST", "SECOND", "THIRD") for w in body): kind = "date"
            elif not body: kind = "command"
            else:
                L = sum(len(w) == 1 for w in body)
                kind = "letters" if L == len(body) else "digits" if L == 0 else "mixed"
            if {"HALF", "APOSTROPHE"} & set(body): kind = "date"      # not a code or a name
            path = f"{ROOT}/wav/{ids[uid]}.sph"
            out.append(dict(id=uid, spk=spk, split=split, words=" ".join(words), cmd=cmd, kind=kind, path=path,
                            ref="" if kind in ("date", "command") else parse(" ".join(body), keep_words=True)))
    return out

def held_out(u):
    """Held-out speakers: half of the AN4 training speakers, chosen by a hash. The AN4 test speakers were looked at
    while the parser was written (first run of the night), so they are development speakers here."""
    return u["split"] == "train" and zlib.crc32(("sayback" + u["spk"]).encode()) % 2 == 0

def audio(path):
    b = open(path, "rb").read()
    return np.frombuffer(b[1024:], "<i2").astype(np.float32) / 32768, 16000
