"""Pool the two 400-question runs per setup: mean accuracy, per-difficulty, paired bootstrap VP-AO, flips between runs."""
import json, random, statistics as st
F = {'aoH': ['ao_haiku_400.jsonl', 'ao_haiku_400_t.jsonl'], 'vpH': ['vp_haiku_400.jsonl', 'vp_haiku_400_t.jsonl'],
     'aoL': ['ao_luna_400.jsonl', 'ao_luna_400_t.jsonl'], 'vpL': ['vp_luna_400.jsonl', 'vp_luna_400_t.jsonl']}
R = {k: [{r['id']: r for r in map(json.loads, open(f))} for f in fs] for k, fs in F.items()}
ids = sorted(R['aoH'][0]); out = {}
for k, runs in R.items():
    m = {i: st.mean(int(r[i]['ex']) for r in runs) for i in ids}
    diff = lambda d: round(100 * st.mean(m[i] for i in ids if runs[0][i]['difficulty'] == d), 1)
    flips = sum(runs[0][i]['ex'] != runs[1][i]['ex'] for i in ids)
    out[k] = dict(ex=round(100 * st.mean(m.values()), 2), runs=[round(100 * st.mean(int(r[i]['ex']) for i in ids), 1) for r in runs],
                  simple=diff('simple'), moderate=diff('moderate'), challenging=diff('challenging'), flips=flips, m=m)
for t in 'HL':
    d = [out['vp' + t]['m'][i] - out['ao' + t]['m'][i] for i in ids]; random.seed(1)
    bs = sorted(sum(random.choice(d) for _ in d) / len(d) for _ in range(5000))
    out['ci' + t] = [round(100 * st.mean(d), 1), round(100 * bs[125], 1), round(100 * bs[4874], 1)]
for k in F: out[k].pop('m')
print(json.dumps(out, indent=1)); json.dump(out, open('pooled.json', 'w'), indent=1)
