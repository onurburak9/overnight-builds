# Time-to-first-audio for spoken answers with Piper (sherpa-onnx, CPU): whole answer vs. first sentence only
# (a streaming TTS path speaks the first sentence while the rest renders).
# Usage: python -I tools/tts_latency.py <piper model dir> <answers dir> [threads]
import sys, glob, time, re, statistics, sherpa_onnx
md, ad = sys.argv[1], sys.argv[2]; th = int(sys.argv[3]) if len(sys.argv) > 3 else 2
m = glob.glob(md + '/*/*.onnx')[0]; base = m.rsplit('/', 1)[0]
tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=m, tokens=base + '/tokens.txt', data_dir=base + '/espeak-ng-data'), num_threads=th)))
tts.generate('warm up', sid=0)
whole, first, dur, words = [], [], [], []
for f in sorted(glob.glob(ad + '/*.txt')):
    t = open(f).read().strip(); s1 = re.split(r'(?<=[.;?!])\s', t, 1)[0]
    a = time.perf_counter(); au = tts.generate(t, sid=0); whole.append((time.perf_counter() - a) * 1000)
    dur.append(len(au.samples) / au.sample_rate); words.append(len(t.split()))
    a = time.perf_counter(); tts.generate(s1, sid=0); first.append((time.perf_counter() - a) * 1000)
md_ = statistics.median
print(f'{len(whole)} answers, {md_(words)} words median, audio {md_(dur):.1f} s median, {th} threads')
print(f'whole answer synth: median {md_(whole):.0f} ms, max {max(whole):.0f} ms; RTF {md_([w / 1000 / d for w, d in zip(whole, dur)]):.2f}')
print(f'first sentence only: median {md_(first):.0f} ms, max {max(first):.0f} ms')
