"""Moderate + challenging questions (158 of the 400): small models (2 runs each, averaged) vs mid-tier models (1 run).
Tokens: Auto Ontology from the gateway log in its question windows; ValuePulse from its AI usage records.
usage: hard.py  -> hard_results.json + hard_results.md"""
import json, os, subprocess, statistics as st, random
HARD = set(json.load(open('split_hard_158.json'))['ids'])
GW = os.environ.get('GW_LOG', 'gateway_usage.jsonl')
PSQL = os.environ.get('PSQL', 'psql')
VP_COMPONENTS = "('intent-agent','pulseiq-sql-engine','ontology-investigation','concept-resolution-tool','sql-generation-tool','clarification-tool','summary-tool','intelligent-dash-chart-selection-tool','visual-intelligence-tool')"
PRICE = {'haiku': (0.10, 0.50), 'gpt-6-luna': (0.10, 0.50), 'sonnet': (2.00, 10.00), 'gpt-6.2-sol': (2.00, 10.00), 'gpt-6.1-terra': (1.00, 5.00)}
gw = [json.loads(l) for l in open(GW)]

def load(f): return [r for r in map(json.loads, open(f)) if r['id'] in HARD] if os.path.exists(f) else []
def ao_tokens(recs):
    tin = tout = 0
    for r in recs:
        for g in gw:
            if r['t0'] - 0.5 <= g['t'] <= r['t1'] + 0.5 and g.get('src', 'ao') == 'ao':
                u = g.get('usage') or {}; tin += u.get('prompt_tokens', 0); tout += u.get('completion_tokens', 0)
    return tin, tout
def vp_tokens(recs):
    tin = tout = 0
    for r in recs:   # per question window: the runs filtered to the hard ids are not contiguous
        q = f"""select coalesce(sum("InputTokens"),0), coalesce(sum("OutputTokens"),0) from "AiUsageRecords" where "ComponentId" in {VP_COMPONENTS}
                and "CreatedAt" between (to_timestamp({r['t0'] - 1}) at time zone 'UTC') and (to_timestamp({r['t1'] + 2}) at time zone 'UTC')"""
        o = subprocess.check_output([PSQL, '-h', 'localhost', '-p', '5433', '-U', 'postgres', '-d', 'valuepulse', '-AtF', '|', '-c', q], env={**os.environ}).decode().strip().split('|')
        tin += int(o[0]); tout += int(o[1])
    return tin, tout

ARMS = {  # (tool, model): [run files]
    ('Auto Ontology', 'haiku'): ['ao_haiku_400.jsonl', 'ao_haiku_400_t.jsonl'],
    ('ValuePulse', 'haiku'): ['vp_haiku_400.jsonl', 'vp_haiku_400_t.jsonl'],
    ('Auto Ontology', 'gpt-6-luna'): ['ao_luna_400.jsonl', 'ao_luna_400_t.jsonl'],
    ('ValuePulse', 'gpt-6-luna'): ['vp_luna_400.jsonl', 'vp_luna_400_t.jsonl'],
    ('Auto Ontology', 'sonnet'): ['ao_sonnet_hard.jsonl'],
    ('ValuePulse', 'sonnet'): ['vp_sonnet_hard.jsonl'],
    ('Auto Ontology', 'gpt-6.1-terra'): ['ao_terra_hard.jsonl'],
    ('ValuePulse', 'gpt-6.1-terra'): ['vp_terra_hard.jsonl'],
}
res, byid = {}, {}
for (tool, model), files in ARMS.items():
    runs = [x for x in (load(f) for f in files) if len(x) == len(HARD)]
    if not runs: continue
    pct = lambda rs, d=None: 100 * sum(r['ex'] for r in rs if d in (None, r['difficulty'])) / sum(1 for r in rs if d in (None, r['difficulty']))
    toks = [(ao_tokens if tool == 'Auto Ontology' else vp_tokens)(rs) for rs in runs]
    tin, tout = st.mean(t[0] for t in toks), st.mean(t[1] for t in toks)
    cost = tin / 1e6 * PRICE[model][0] + tout / 1e6 * PRICE[model][1]
    res[f'{tool} · {model}'] = dict(runs=len(runs), ex=round(st.mean(pct(rs) for rs in runs), 1),
        moderate=round(st.mean(pct(rs, 'moderate') for rs in runs), 1), challenging=round(st.mean(pct(rs, 'challenging') for rs in runs), 1),
        median_s=round(st.mean(st.median(r['secs'] for r in rs) for rs in runs), 1),
        cost_158=round(cost, 2), cents_per_q=round(100 * cost / len(HARD), 2), in_tokens=int(tin), out_tokens=int(tout))
    byid[(tool, model)] = {i: st.mean(int(r['ex']) for rs in runs for r in rs if r['id'] == i) for i in HARD}

def ci(a, b):   # paired bootstrap of the per-question difference (b - a), averaged over runs
    ids = sorted(HARD); d = [byid[b][i] - byid[a][i] for i in ids]; random.seed(1)
    bs = sorted(sum(random.choice(d) for _ in d) / len(d) for _ in range(5000))
    return round(100 * sum(d) / len(d), 1), round(100 * bs[125], 1), round(100 * bs[4874], 1)
pairs = {}
for m in ('haiku', 'gpt-6-luna', 'sonnet', 'gpt-6.1-terra'):
    if ('Auto Ontology', m) in byid and ('ValuePulse', m) in byid: pairs[f'VP - AO · {m}'] = ci(('Auto Ontology', m), ('ValuePulse', m))
for t in ('Auto Ontology', 'ValuePulse'):
    for s, b in (('haiku', 'sonnet'), ('gpt-6-luna', 'gpt-6.1-terra')):
        if (t, s) in byid and (t, b) in byid: pairs[f'{t} · {b} - {s}'] = ci((t, s), (t, b))
json.dump({'n': len(HARD), 'arms': res, 'paired': pairs}, open('hard_results.json', 'w'), indent=1)
L = [f'Moderate + challenging questions (n={len(HARD)}: 124 moderate, 34 challenging)', '',
     '| Tool · model | Runs | Exact | Moderate | Challenging | Median s | Cost / 158 | ¢ / question |', '|---|---|---|---|---|---|---|---|']
for k, r in res.items():
    L.append(f"| {k} | {r['runs']} | {r['ex']}% | {r['moderate']}% | {r['challenging']}% | {r['median_s']} | ${r['cost_158']} | {r['cents_per_q']} |")
L.append('')
for k, (d, lo, hi) in pairs.items(): L.append(f'- {k}: {d:+} pts (95% CI {lo:+} to {hi:+})')
open('hard_results.md', 'w').write('\n'.join(L) + '\n'); print('\n'.join(L))
