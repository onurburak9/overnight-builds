import sys, glob, sherpa_onnx
md, ad = sys.argv[1], sys.argv[2]
m = glob.glob(md + '/*/*.onnx')[0]; base = m.rsplit('/', 1)[0]
tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=m, tokens=base + '/tokens.txt', data_dir=base + '/espeak-ng-data'), num_threads=2)))
r = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=ad + '/base.en-encoder.int8.onnx', decoder=ad + '/base.en-decoder.int8.onnx', tokens=ad + '/base.en-tokens.txt', num_threads=2)
lines = ['The biggest change: chest and shoulders up 0.9, and back up 0.7.', 'Chest and shoulders is down by 1.8 over four weeks.', 'No sessions this week. The biggest change: chest and shoulders down 0.9.', 'Chest and shoulders is down by 1.1 over four weeks; about two push days a week would bring it back.']
print('speakers', tts.num_speakers)
for sid in [0, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144]:
    ok = 0; heard = []
    for t in lines:
        a = tts.generate(t, sid=sid, speed=1.0); s = r.create_stream(); s.accept_waveform(a.sample_rate, a.samples); r.decode_stream(s)
        h = s.result.text.lower(); ok += 'chest' in h; heard.append(h.split(' and ')[0][-25:])
    print(sid, ok, '/', len(lines), heard)
