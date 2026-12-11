import os
"""Final numbers for the video and the write-up: original BIRD Mini-Dev (2025-07-04 archive), Claude Haiku 5.5, both tools.
Writes final.json. ValuePulse cost from its AI usage records in the run window (cache reads/writes priced separately);
Auto Ontology cost from the local gateway's token log in each question's window."""
import json, subprocess, statistics as st, random, bisect
PSQL = os.environ.get('PSQL', 'psql')
HAIKU = dict(inp=0.10, out=0.50, cache_write=0.125, cache_read=0.01)  # $ per M tokens
M = {q['question_id']: q for q in json.load(open('split_minidev2025.json'))['questions']}
L = lambda f: {r['id']: r for r in map(json.loads, open(f))}
vp, ao = L('vp_final_minidev2025.jsonl'), L('ao_haiku_minidev2025.jsonl')
ids = sorted(set(vp) & set(ao))
def acc(x, d=None):
    s = [i for i in ids if d in (None, M[i]['difficulty'])]
    return round(100 * st.mean(x[i]['ex'] for i in s), 1), len(s)
d = [int(vp[i]['ex']) - int(ao[i]['ex']) for i in ids]; random.seed(1)
bs = sorted(sum(random.choice(d) for _ in d) / len(d) for _ in range(5000))
t0, t1 = open('final_t0.txt').read().strip(), open('final_t1.txt').read().strip()
def vp_usage(components):
    q = f"""select coalesce(sum("InputTokens"),0), coalesce(sum("OutputTokens"),0), coalesce(sum("CacheReadTokens"),0), coalesce(sum("CacheWriteTokens"),0), count(*)
            from "AiUsageRecords" where "CreatedAt" between '{t0}' and '{t1}' and "ComponentId" in ({','.join("'" + c + "'" for c in components)})"""
    i, o, cr, cw, n = map(int, subprocess.check_output([PSQL, '-h', 'localhost', '-p', '5433', '-U', 'postgres', '-d', 'valuepulse', '-AtF', '|', '-c', q], env={**os.environ}).decode().strip().split('|'))
    cost = (i * HAIKU['inp'] + o * HAIKU['out'] + cr * HAIKU['cache_read'] + cw * HAIKU['cache_write']) / 1e6
    return dict(calls=n, inp=i, out=o, cache_read=cr, cache_write=cw, cost=round(cost, 2))
SQL_PART = ['intent-agent', 'pulseiq-sql-engine', 'pulseiq-sql-tiebreak']
ALL_PART = SQL_PART + ['intelligent-dash-chart-selection-tool', 'icon-selection-tool', 'summary-tool', 'visual-intelligence-tool']
gw = sorted((json.loads(l) for l in open('../gw/chat_usage.jsonl')), key=lambda g: g['t'])
gw = [g for g in gw if g.get('src', 'ao') == 'ao']; ts = [g['t'] for g in gw]
ai = ao_out = calls = 0
for i in ids:
    r = ao[i]
    for g in gw[bisect.bisect_left(ts, r['t0'] - 0.5):bisect.bisect_right(ts, r['t1'] + 0.5)]:
        u = g.get('usage') or {}; ai += u.get('prompt_tokens', 0); ao_out += u.get('completion_tokens', 0); calls += 1
out = dict(
    n=len(ids), set='BIRD Mini-Dev (original, 2025-07-04 archive), all databases except california_schools', model='Claude Haiku 5.5',
    vp=dict(ex=acc(vp)[0], **{k: acc(vp, k)[0] for k in ('simple', 'moderate', 'challenging')}, median_s=round(st.median(vp[i]['secs'] for i in ids), 1),
            sql=vp_usage(SQL_PART), all=vp_usage(ALL_PART)),
    ao=dict(ex=acc(ao)[0], **{k: acc(ao, k)[0] for k in ('simple', 'moderate', 'challenging')}, median_s=round(st.median(ao[i]['secs'] for i in ids), 1),
            all=dict(calls=calls, inp=ai, out=ao_out, cost=round((ai * HAIKU['inp'] + ao_out * HAIKU['out']) / 1e6, 2))),
    counts={k: acc(vp, k)[1] for k in ('simple', 'moderate', 'challenging')},
    paired=dict(diff=round(100 * st.mean(d), 1), lo=round(100 * bs[125], 1), hi=round(100 * bs[4874], 1), only_vp=d.count(1), only_ao=d.count(-1)),
    askdata=dict(ex=73.0, model='GPT-4o', source='Shkapenyuk et al. 2025, Table 2 (Mini-Dev, with hints, their schema linking)'),
)
json.dump(out, open('final.json', 'w'), indent=1); print(json.dumps(out, indent=1))
