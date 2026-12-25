"""python spelling.py: can the recogniser take a name spelled out loud? Three ways of saying the letters, same voices. Writes spelling.json."""
import json, re
from concurrent.futures import ProcessPoolExecutor
NAMES = ["Kevin Brooks", "Judy Palmer", "Martha Reed", "Karen Clarke", "Steven Price", "Omar Haddad"]
VOICES = [75, 100, 250, 300]
AS_IN = dict(zip("abcdefghijklmnopqrstuvwxyz", "apple boy cat dog echo fox green hotel ice jack king lemon mike nancy orange peter queen robert sam tom uncle victor whiskey x-ray yellow zebra".split()))
WAYS = {"whole": lambda n: f"{n}.",
        "letters": lambda n: f"The name is {n}, " + ", ".join(n.split()[1].upper()) + ".",
        "as in": lambda n: f"The name is {n}, " + ", ".join(f"{c.upper()} as in {AS_IN[c]}" for c in n.split()[1].lower()) + "."}
def one(a):
    from blindspots.realaudio import say, write_down
    way, name, v = a
    return dict(way=way, name=name, voice=v, heard=write_down(say(WAYS[way](name), v)))
def letters(way, t):
    """The surname as spelled in the recogniser's text."""
    t = t.lower()
    if way == "as in": return "".join(w[0] for w in re.findall(r"\b(?:as|is|\ws)(?: (?:as|is))? (?:in|an?),? (\w+)", t))  # it often writes "R is in Robert"
    runs = re.findall(r"(?:\b[a-z]\b[\s,.-]*){2,}", t)
    return re.sub(r"[^a-z]", "", runs[-1]) if runs else ""
if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex: out = list(ex.map(one, [(w, n, v) for w in WAYS for n in NAMES for v in VOICES]))
    for o in out:
        last = o["name"].split()[1].lower()
        o["ok"] = o["name"].lower() == re.sub(r"[^a-z ]", "", o["heard"].lower()).strip() if o["way"] == "whole" else letters(o["way"], o["heard"]) == last
    json.dump(out, open("spelling.json", "w"), indent=1)
    for w in WAYS: print(w, sum(o["ok"] for o in out if o["way"] == w), "of", sum(o["way"] == w for o in out))
    for o in out: print("  ", o["way"], o["voice"], o["name"], "|", o["heard"], "|", o["ok"])
