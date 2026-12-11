"""Results for the BIRD 400 head-to-head: 2 tools x 2 models. Writes results.json and results.md.
Tokens: Auto Ontology from the gateway log (its calls only, per question window); ValuePulse from its own AI usage records
(answering components only). Prices per 1M tokens (in/out): Haiku 5.5 0.10/0.50, gpt-6-luna 0.10/0.50."""
import json, random, statistics as st, subprocess, collections, os
ARMS = {('auto_ontology', 'haiku'): 'ao_haiku_400.jsonl', ('valuepulse', 'haiku'): 'vp_haiku_400.jsonl',
        ('auto_ontology', 'gpt-6-luna'): 'ao_luna_400.jsonl', ('valuepulse', 'gpt-6-luna'): 'vp_luna_400.jsonl'}
import os as _os
RUN = _os.environ.get('RUN', '1')   # 1 = first runs, 2 = second runs (files ending _t)
if RUN == '2': ARMS = {k: v.replace('.jsonl', '_t.jsonl') for k, v in ARMS.items()}
PRICE = {'haiku': (0.10, 0.50), 'gpt-6-luna': (0.10, 0.50)}
GW = os.environ.get('GW_LOG', 'gateway_usage.jsonl')
PSQL = os.environ.get('PSQL', 'psql')
VP_COMPONENTS = "('intent-agent','pulseiq-sql-engine','ontology-investigation','concept-resolution-tool','sql-generation-tool','clarification-tool','summary-tool','intelligent-dash-chart-selection-tool','visual-intelligence-tool')"
gw = [json.loads(l) for l in open(GW)]
def ao_tokens(recs):
    tin = tout = calls = 0
    for r in recs:
        for g in gw:
            if r['t0'] - 0.5 <= g['t'] <= r['t1'] + 0.5 and g.get('src', 'ao') == 'ao':
                u = g.get('usage') or {}; tin += u.get('prompt_tokens', 0); tout += u.get('completion_tokens', 0); calls += 1
    return tin, tout, calls
def vp_tokens(recs):
    t0 = min(r['t0'] for r in recs) - 1; t1 = max(r['t1'] for r in recs) + 2
    q = f"""select coalesce(sum("InputTokens"),0), coalesce(sum("OutputTokens"),0), count(*) from "AiUsageRecords" where "ComponentId" in {VP_COMPONENTS}
            and "CreatedAt" between (to_timestamp({t0}) at time zone 'UTC') and (to_timestamp({t1}) at time zone 'UTC')"""
    o = subprocess.check_output([PSQL, '-h', 'localhost', '-p', '5433', '-U', 'postgres', '-d', 'valuepulse', '-AtF', '|', '-c', q], env={**os.environ}).decode().strip().split('|')
    return int(o[0]), int(o[1]), int(o[2])
def ci(diffs, n_boot=10000, seed=1):
    rng = random.Random(seed); n = len(diffs)
    bs = sorted(sum(rng.choice(diffs) for _ in range(n)) / n for _ in range(n_boot))
    return 100 * bs[int(.025 * n_boot)], 100 * bs[int(.975 * n_boot)]
res = {}; data = {}
for (tool, model), f in ARMS.items():
    if not os.path.exists(f): continue
    R = {json.loads(l)['id']: json.loads(l) for l in open(f)}
    data[(tool, model)] = R
    recs = list(R.values()); n = len(recs)
    if not recs: continue
    tin, tout, calls = (ao_tokens if tool == 'auto_ontology' else vp_tokens)(recs)
    secs = sorted(r['secs'] for r in recs)
    by = lambda key: {k: f"{sum(r['ex'] for r in v)}/{len(v)}" for k, v in sorted(collections.defaultdict(list, {k: [r for r in recs if r[key] == k] for k in {r[key] for r in recs}}).items())}
    res[f'{tool} · {model}'] = dict(n=n, ex=sum(r['ex'] for r in recs), ex_pct=round(100 * sum(r['ex'] for r in recs) / n, 1),
        relaxed=sum(r['covers'] for r in recs), relaxed_pct=round(100 * sum(r['covers'] for r in recs) / n, 1),
        no_sql=sum(not r['sql'] for r in recs), exec_errors=sum('exec_error' in r for r in recs),
        median_s=round(st.median(secs), 1), p90_s=round(secs[int(.9 * n)], 1), in_tokens=tin, out_tokens=tout, llm_calls=calls,
        cost_usd=round(tin / 1e6 * PRICE[model][0] + tout / 1e6 * PRICE[model][1], 2), by_db=by('db'), by_difficulty=by('difficulty'))
pairs = {}
for model in ('haiku', 'gpt-6-luna'):
    a, v = data.get(('auto_ontology', model)), data.get(('valuepulse', model))
    if not a or not v: continue
    ids = sorted(set(a) & set(v)); d = [int(v[i]['ex']) - int(a[i]['ex']) for i in ids]
    lo, hi = ci(d)
    pairs[model] = dict(n=len(ids), vp_minus_ao_pts=round(100 * sum(d) / len(ids), 1), ci95=[round(lo, 1), round(hi, 1)],
                        both=sum(a[i]['ex'] and v[i]['ex'] for i in ids), only_ao=sum(a[i]['ex'] and not v[i]['ex'] for i in ids), only_vp=sum(v[i]['ex'] and not a[i]['ex'] for i in ids))
json.dump({'arms': res, 'paired': pairs}, open(f'results_run{RUN}.json', 'w'), indent=1)
lines = ['| Tool · model | EX (official) | Relaxed | Median s | p90 s | Tokens in / out | Cost |', '|---|---|---|---|---|---|---|']
for k, r in res.items():
    lines.append(f"| {k} | {r['ex']}/{r['n']} ({r['ex_pct']}%) | {r['relaxed_pct']}% | {r['median_s']} | {r['p90_s']} | {r['in_tokens']/1e6:.2f}M / {r['out_tokens']/1e6:.2f}M | ${r['cost_usd']} |")
lines.append('')
for m, p in pairs.items():
    lines.append(f"- {m}: ValuePulse − Auto Ontology = {p['vp_minus_ao_pts']:+} pts (95% CI {p['ci95'][0]:+} to {p['ci95'][1]:+}); both right {p['both']}, only AO {p['only_ao']}, only VP {p['only_vp']}")
open(f'results_run{RUN}.md', 'w').write('\n'.join(lines) + '\n'); print('\n'.join(lines))
