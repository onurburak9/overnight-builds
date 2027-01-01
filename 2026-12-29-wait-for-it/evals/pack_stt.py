"""results/stt.json.gz <-> STT_DIR/NAME.json. usage: pack_stt.py pack|unpack STT_DIR FILE.json.gz"""
import glob, gzip, json, os, sys
how, d, f = sys.argv[1:4]
if how == 'pack': json.dump({os.path.basename(p)[:-5]: json.load(open(p)) for p in sorted(glob.glob(d + '/*.json'))}, gzip.open(f, 'wt'), separators=(',', ':'))
else:
    for n, v in json.load(gzip.open(f, 'rt')).items(): json.dump(v, open(f'{d}/{n}.json', 'w'), separators=(',', ':'))
