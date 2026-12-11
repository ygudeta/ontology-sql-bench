"""Mini-Dev results for one model, both tools: accuracy (overall, by difficulty), paired difference with bootstrap CI,
median time, model calls and cost.
usage: MODEL=haiku|luna|sonnet VP_FILE=... AO_FILE=... T0=... T1=... OUT=final_<model>.json python3 final_model.py
ValuePulse tokens come from its AI usage records in [T0, T1]; Auto Ontology's from the local gateway's log in each
question's window (src=ao). OpenAI-style usage counts cached tokens inside the input; Anthropic's doesn't."""
import os, json, subprocess, statistics as st, random, bisect
PSQL = os.environ.get('PSQL', 'psql')
# $ per M tokens: input, output, cache write, cache read; openai = cached tokens are part of the input count
PRICES = {
    'haiku': dict(label='Claude Haiku 5.5', inp=0.10, out=0.50, cw=0.125, cr=0.01, openai=False),
    'sonnet': dict(label='Claude Sonnet 5.5', inp=2.00, out=10.00, cw=2.50, cr=0.20, openai=False),
    'luna': dict(label='gpt-6-luna', inp=0.10, out=0.50, cw=0.10, cr=0.01, openai=True),
}
model = os.environ['MODEL']; PR = PRICES[model]
M = {q['question_id']: q for q in json.load(open('split_minidev2025.json'))['questions']}
L = lambda f: {r['id']: r for r in map(json.loads, open(f))}
vp, ao = L(os.environ['VP_FILE']), L(os.environ['AO_FILE'])
ids = sorted(set(vp) & set(ao))
def acc(x, d=None):
    s = [i for i in ids if d in (None, M[i]['difficulty'])]
    return round(100 * st.mean(x[i]['ex'] for i in s), 1), len(s)
d = [int(vp[i]['ex']) - int(ao[i]['ex']) for i in ids]; random.seed(1)
bs = sorted(sum(random.choice(d) for _ in d) / len(d) for _ in range(5000))
t0, t1 = open(os.environ['T0']).read().strip(), open(os.environ['T1']).read().strip()
def cost(inp, out, cr=0, cw=0):
    uncached = inp - cr if PR['openai'] else inp
    return (uncached * PR['inp'] + out * PR['out'] + cr * PR['cr'] + cw * PR['cw']) / 1e6
def vp_usage(components):
    q = f"""select coalesce(sum("InputTokens"),0), coalesce(sum("OutputTokens"),0), coalesce(sum("CacheReadTokens"),0), coalesce(sum("CacheWriteTokens"),0), count(*)
            from "AiUsageRecords" where "CreatedAt" between '{t0}' and '{t1}' and "ComponentId" in ({','.join("'" + c + "'" for c in components)})"""
    i, o, cr, cw, n = map(int, subprocess.check_output([PSQL, '-h', 'localhost', '-p', '5433', '-U', 'postgres', '-d', 'valuepulse', '-AtF', '|', '-c', q],
                                                       env={**os.environ, 'PGPASSWORD': os.environ.get('VP_PGPASSWORD', 'postgres')}).decode().strip().split('|'))
    return dict(calls=n, inp=i, out=o, cache_read=cr, cache_write=cw, cost=round(cost(i, o, cr, cw), 2))
SQL_PART = ['intent-agent', 'pulseiq-sql-engine', 'pulseiq-sql-tiebreak']
ALL_PART = SQL_PART + ['intelligent-dash-chart-selection-tool', 'icon-selection-tool', 'summary-tool', 'visual-intelligence-tool']
gw = sorted((json.loads(l) for l in open(os.environ.get('GW_LOG', '../gw/chat_usage.jsonl'))), key=lambda g: g['t'])
gw = [g for g in gw if g.get('src', 'ao') == 'ao']; ts = [g['t'] for g in gw]
ai = aout = acr = calls = 0
for i in ids:
    r = ao[i]
    for g in gw[bisect.bisect_left(ts, r['t0'] - 0.5):bisect.bisect_right(ts, r['t1'] + 0.5)]:
        u = g.get('usage') or {}; ai += u.get('prompt_tokens', 0); aout += u.get('completion_tokens', 0); calls += 1
        acr += (u.get('prompt_tokens_details') or {}).get('cached_tokens', 0) or 0
out = dict(
    n=len(ids), model=PR['label'], set='BIRD Mini-Dev (original, 2025-07-04 archive), all databases except california_schools',
    vp=dict(ex=acc(vp)[0], **{k: acc(vp, k)[0] for k in ('simple', 'moderate', 'challenging')}, median_s=round(st.median(vp[i]['secs'] for i in ids), 1),
            errors=sum(1 for i in ids if vp[i].get('err')), sql=vp_usage(SQL_PART), all=vp_usage(ALL_PART)),
    ao=dict(ex=acc(ao)[0], **{k: acc(ao, k)[0] for k in ('simple', 'moderate', 'challenging')}, median_s=round(st.median(ao[i]['secs'] for i in ids), 1),
            errors=sum(1 for i in ids if ao[i].get('err')),
            all=dict(calls=calls, inp=ai, out=aout, cache_read=acr, cost=round(cost(ai, aout, acr if PR['openai'] else 0), 2))),
    counts={k: acc(vp, k)[1] for k in ('simple', 'moderate', 'challenging')},
    paired=dict(diff=round(100 * st.mean(d), 1), lo=round(100 * bs[125], 1), hi=round(100 * bs[4874], 1), only_vp=d.count(1), only_ao=d.count(-1)),
)
json.dump(out, open(os.environ.get('OUT', f'final_{model}.json'), 'w'), indent=1); print(json.dumps(out, indent=1))
