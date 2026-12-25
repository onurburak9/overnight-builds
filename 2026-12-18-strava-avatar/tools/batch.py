import sys, glob, os, re, json, sherpa_onnx, soundfile as sf
md, ad, wd = sys.argv[1], sys.argv[2], sys.argv[3]
P = os.path.basename(ad.rstrip('/')).replace('sherpa-onnx-whisper-', '')
m = glob.glob(md + '/*/*.onnx')[0]; base = m.rsplit('/', 1)[0]
tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=m, tokens=base + '/tokens.txt', data_dir=base + '/espeak-ng-data'), num_threads=2)))
r = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=ad + '/' + P + '-encoder.int8.onnx', decoder=ad + '/' + P + '-decoder.int8.onnx', tokens=ad + '/' + P + '-tokens.txt', num_threads=2)
UNITS = {'zero':0,'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'thirteen':13,'fourteen':14,'fifteen':15,'sixteen':16,'seventeen':17,'eighteen':18,'nineteen':19}
TENS = {'twenty':20,'thirty':30,'forty':40,'fifty':50}
def nums(t):
    toks = re.findall(r'\d+(?:\.\d+)?|[a-z]+', t.lower().replace('-', ' ')); out = []; i = 0
    while i < len(toks):
        w = toks[i]
        if re.match(r'\d', w): out.append(w)
        elif w in TENS:
            v = TENS[w]
            if i + 1 < len(toks) and toks[i + 1] in UNITS and UNITS[toks[i + 1]] < 10: v += UNITS[toks[i + 1]]; i += 1
            out.append(str(v))
        elif w in UNITS and w != 'zero': out.append(str(UNITS[w]))
        i += 1
    return out
traits = ['chest and shoulders', 'back', 'legs', 'core', 'engine', 'endurance']
res = []; secs = 0
for f in sorted(glob.glob(wd + '/*.txt')):
    text = open(f).read(); a = tts.generate(text, sid=0, speed=1.0); secs += len(a.samples) / a.sample_rate
    s = r.create_stream(); s.accept_waveform(a.sample_rate, a.samples); r.decode_stream(s); heard = s.result.text
    ok_n = nums(text) == nums(heard)
    tr_t = [x for x in traits if x in text.lower()]; ok_t = all(x in heard.lower() for x in tr_t)
    res.append({'week': os.path.basename(f)[:-4], 'nums_ok': ok_n, 'traits_ok': ok_t, 'said': nums(text), 'heard': nums(heard), 'text': text, 'asr': heard})
bad = [x for x in res if not (x['nums_ok'] and x['traits_ok'])]
print(json.dumps({'weeks': len(res), 'numbers_ok': sum(x['nums_ok'] for x in res), 'traits_ok': sum(x['traits_ok'] for x in res), 'audio_min': round(secs / 60, 1)}))
for x in bad[:8]: print(x['week'], x['said'], x['heard'], '|', x['asr'])
json.dump(res, open(sys.argv[4] if len(sys.argv) > 4 else '/tmp/tts/roundtrip.json', 'w'), indent=1)
