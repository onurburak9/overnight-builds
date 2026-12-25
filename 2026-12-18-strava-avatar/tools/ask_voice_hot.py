# Same as ask_voice.py, but transcribes with an offline zipformer transducer three ways: greedy, beam search,
# and beam search with hotwords (contextual biasing) for the trait and muscle words.
# Usage: python -I tools/ask_voice_hot.py <piper dir> <zipformer dir> <bpe.vocab> <hotwords.txt> <score> <out.json> <set.json>
# bpe.vocab: awk '{print $1"\t"(length($1)>1?length($1):0.5)}' <zipformer>/tokens.txt | grep -v "^<" > bpe.vocab (the model ships no bpe.model; piece length as score, longest piece first)
import sys, glob, os, json, sherpa_onnx
md, zd, vocab, hot, score, out = sys.argv[1:7]
m = glob.glob(md + '/*/*.onnx')[0]; base = m.rsplit('/', 1)[0]
tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=m, tokens=base + '/tokens.txt', data_dir=base + '/espeak-ng-data'), num_threads=4)))
def rec(**kw):
    return sherpa_onnx.OfflineRecognizer.from_transducer(encoder=zd + '/encoder-epoch-99-avg-1.int8.onnx', decoder=zd + '/decoder-epoch-99-avg-1.int8.onnx',
        joiner=zd + '/joiner-epoch-99-avg-1.int8.onnx', tokens=zd + '/tokens.txt', num_threads=4, **kw)
R = {'greedy': rec(), 'beam': rec(decoding_method='modified_beam_search'),
     'hot': rec(decoding_method='modified_beam_search', hotwords_file=hot, hotwords_score=float(score), modeling_unit='bpe', bpe_vocab=vocab)}
rows = {k: [] for k in R}; i = 0
for f in sys.argv[7:]:
    for q, intent, trait in json.load(open(f)):
        a = tts.generate(q, sid=(i * 37) % 900, speed=1.0); i += 1
        for k, r in R.items():
            s = r.create_stream(); s.accept_waveform(a.sample_rate, a.samples); r.decode_stream(s)
            rows[k].append([q, s.result.text.strip().lower(), intent, trait, os.path.basename(f)])
for k in R: json.dump(rows[k], open(out.replace('.json', f'_{k}.json'), 'w'), indent=0)
print(i, 'questions')
