"""Keep only synthetic voices the recogniser understands on neutral sentences, so a bad voice isn't counted against an agent."""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from difflib import SequenceMatcher
S = ["The weather turned cold before the train left the station.", "Please leave the blue folder on my desk.", "She bought tomatoes and bread at the market.",
     "Tuesday was quiet, but Thursday was busy.", "My brother plays the piano every evening.", "Turn left after the bridge and stop."]
def one(v):
    from blindspots.realaudio import say, write_down
    from blindspots.checks import plain
    return v, sum(SequenceMatcher(None, plain(s), plain(write_down(say(s, v)))).ratio() for s in S) / len(S)
if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex: r = sorted(ex.map(one, range(0, 900, 25)), key=lambda x: -x[1])
    json.dump(r, open("voices.json", "w")); print(r[:12], r[-4:])
