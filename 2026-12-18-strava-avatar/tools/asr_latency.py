# Time Whisper tiny.en vs base.en (sherpa-onnx, int8, CPU) on the same Piper audio of 40 questions.
# Usage: python -I tools/asr_latency.py <piper dir> <whisper dir>... <set.json>
import sys, glob, os, json, time, statistics, sherpa_onnx
md, ads, qf = sys.argv[1], sys.argv[2:-1], sys.argv[-1]
m = glob.glob(md + '/*/*.onnx')[0]; base = m.rsplit('/', 1)[0]
tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=m, tokens=base + '/tokens.txt', data_dir=base + '/espeak-ng-data'), num_threads=2)))
audio = [tts.generate(q, sid=(i * 37) % 900, speed=1.0) for i, (q, _, _) in enumerate(json.load(open(qf)))]
secs = [len(a.samples) / a.sample_rate for a in audio]
print('audio', round(statistics.median(secs), 2), 's median per question')
for ad in ads:
    P = os.path.basename(ad.rstrip('/')).replace('sherpa-onnx-whisper-', '')
    r = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=ad + '/' + P + '-encoder.int8.onnx', decoder=ad + '/' + P + '-decoder.int8.onnx', tokens=ad + '/' + P + '-tokens.txt', num_threads=2)
    ts = []
    for a in audio:
        t0 = time.perf_counter(); s = r.create_stream(); s.accept_waveform(a.sample_rate, a.samples); r.decode_stream(s); ts.append(time.perf_counter() - t0)
    ts.sort(); print(P, 'median', round(ts[len(ts) // 2] * 1000), 'ms, p90', round(ts[int(len(ts) * 0.9)] * 1000), 'ms (2 threads)')
