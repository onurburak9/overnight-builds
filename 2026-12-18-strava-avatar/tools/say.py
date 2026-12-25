import sys, sherpa_onnx, soundfile as sf, time
d = sys.argv[1]; text = open(sys.argv[2]).read(); out = sys.argv[3]; sid = int(sys.argv[4]) if len(sys.argv) > 4 else 0
import glob
m = glob.glob(d + '/*/*.onnx')[0]; base = m.rsplit('/', 1)[0]
cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=m, tokens=base + '/tokens.txt', data_dir=base + '/espeak-ng-data'), num_threads=2))
tts = sherpa_onnx.OfflineTts(cfg); t = time.time()
a = tts.generate(text, sid=sid, speed=1.0)
sf.write(out, a.samples, a.sample_rate); print('secs audio', round(len(a.samples) / a.sample_rate, 1), 'gen', round(time.time() - t, 1), 'sr', a.sample_rate)
