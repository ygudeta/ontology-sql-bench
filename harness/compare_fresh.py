import os
"""Old vs new SQL engine on the same questions: accuracy (official EX), by difficulty, paired bootstrap CI, tokens/cost, tie-break rate.
usage: compare_fresh.py <split.json> name=file.jsonl[:backend.log] ...   (prices: Haiku $0.10/$0.50, Sonnet $2/$10 per M)"""
import json, sys, re, subprocess, random, statistics as st
PSQL = os.environ.get('PSQL', 'psql')
COMP = "('intent-agent','pulseiq-sql-engine','pulseiq-sql-tiebreak')"
S = {q['question_id']: q for q in json.load(open(sys.argv[1]))['questions']}
def usage(recs):
    by = {}
    for r in recs:
        q = f"""select "ComponentId", "ModelId", coalesce(sum("InputTokens"),0), coalesce(sum("OutputTokens"),0) from "AiUsageRecords" where "ComponentId" in {COMP}
                and "CreatedAt" between (to_timestamp({r['t0'] - 1}) at time zone 'UTC') and (to_timestamp({r['t1'] + 2}) at time zone 'UTC') group by 1, 2"""
        for line in subprocess.check_output([PSQL, '-h', 'localhost', '-p', '5433', '-U', 'postgres', '-d', 'valuepulse', '-AtF', '|', '-c', q], env={**os.environ}).decode().split('\n'):
            if not line.strip(): continue
            c, m, i, o = line.split('|'); k = (c, m); a = by.setdefault(k, [0, 0]); a[0] += int(i); a[1] += int(o)
    return by
price = lambda m: (2.0, 10.0) if 'sonnet' in m else (0.10, 0.50)
arms = {}
for a in sys.argv[2:]:
    name, rest = a.split('=', 1); f, _, log = rest.partition(':')
    R = {r['id']: r for r in map(json.loads, open(f)) if r['id'] in S}
    u = usage(R.values()); cost = sum(i / 1e6 * price(m)[0] + o / 1e6 * price(m)[1] for (c, m), (i, o) in u.items())
    tb = None
    if log:
        lines = [l for l in open(log) if 'PulseIQ timing' in l and 'path=engine' in l]
        tb = f"{sum('engine_tiebreak=' in l for l in lines)}/{len(lines)}"
    arms[name] = dict(R=R, n=len(R), ex=100 * st.mean(r['ex'] for r in R.values()), med=st.median(r['secs'] for r in R.values()), cost=cost, tb=tb, usage=u,
                      **{d: 100 * st.mean(r['ex'] for r in R.values() if r['difficulty'] == d) for d in ('simple', 'moderate', 'challenging')})
print(f"| Engine | n | Exact | Simple | Moderate | Challenging | Median s | Cost / {len(S)} | Tie-breaks |\n|---|---|---|---|---|---|---|---|---|")
for k, a in arms.items():
    print(f"| {k} | {a['n']} | {a['ex']:.1f}% | {a['simple']:.1f}% | {a['moderate']:.1f}% | {a['challenging']:.1f}% | {a['med']:.1f} | ${a['cost']:.2f} | {a['tb'] or '-'} |")
names = list(arms); base = arms[names[0]]
for k in names[1:]:
    ids = sorted(set(base['R']) & set(arms[k]['R'])); d = [int(arms[k]['R'][i]['ex']) - int(base['R'][i]['ex']) for i in ids]; random.seed(1)
    bs = sorted(sum(random.choice(d) for _ in d) / len(d) for _ in range(5000))
    print(f"- {k} − {names[0]}: {100*st.mean(d):+.1f} pts (95% CI {100*bs[125]:+.1f} to {100*bs[4874]:+.1f}); fixed {sum(x == 1 for x in d)}, broke {sum(x == -1 for x in d)}")
for k, a in arms.items(): print(k, {f'{c}/{m}': v for (c, m), v in a['usage'].items()})
