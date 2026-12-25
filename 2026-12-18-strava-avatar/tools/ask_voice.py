# Speak each labelled question with Piper (a different libritts_r voice per question), transcribe it with
# Whisper, and write [question, transcript, intent, trait] rows, so the router can be scored on real ASR text.
# Usage: python -I tools/ask_voice.py <piper model dir> <whisper dir> <out.json> <set.json>...
import sys, glob, os, json, sherpa_onnx
md, ad, out = sys.argv[1], sys.argv[2], sys.argv[3]
P = os.path.basename(ad.rstrip('/')).replace('sherpa-onnx-whisper-', '')
m = glob.glob(md + '/*/*.onnx')[0]; base = m.rsplit('/', 1)[0]
tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=m, tokens=base + '/tokens.txt', data_dir=base + '/espeak-ng-data'), num_threads=4)))
r = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=ad + '/' + P + '-encoder.int8.onnx', decoder=ad + '/' + P + '-decoder.int8.onnx', tokens=ad + '/' + P + '-tokens.txt', num_threads=4)
rows = []; i = 0
for f in sys.argv[4:]:
    for q, intent, trait in json.load(open(f)):
        a = tts.generate(q, sid=(i * 37) % int(os.environ.get('SPEAKERS', '900')), speed=1.0); i += 1
        s = r.create_stream(); s.accept_waveform(a.sample_rate, a.samples); r.decode_stream(s)
        rows.append([q, s.result.text.strip(), intent, trait, os.path.basename(f)])
json.dump(rows, open(out, 'w'), indent=0)
print(len(rows), 'questions')
