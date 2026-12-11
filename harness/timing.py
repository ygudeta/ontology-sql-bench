"""Split ValuePulse latency per phase from 'PulseIQ timing' backend log lines, joined to harness rows by question text.
usage: timing.py <run.jsonl> <backend.log> [ao.jsonl]"""
import json, re, sys, statistics as st
run, log = sys.argv[1], sys.argv[2]
S = {q['question_id']: q for q in json.load(open('split_bird_400.json'))['questions']}
rx = re.compile(r'PulseIQ timing product=(\S+) path=(\S+) (.*?) q=(.*)$')
lines, cur = [], None
for l in open(log):
    if 'PulseIQ timing' in l: cur = l.rstrip('\n')
    elif cur is not None:   # the q= text can wrap; console logger puts it on one line though
        lines.append(cur); cur = None
if cur: lines.append(cur)
key = lambda t: re.sub(r'\s+', ' ', t.split('\n')[0]).strip()[:50]
by_q = {}
for l in lines:
    m = rx.search(l)
    if not m: continue
    ph = {k: int(v) for k, v in (kv.split('=') for kv in m.group(3).split())}
    by_q.setdefault(key(m.group(4)), []).append((m.group(2), ph))
R = [json.loads(l) for l in open(run)]
rows = []
for r in R:
    q = S[r['id']]; msg = (q['question'] + (f"\nEvidence: {q['evidence']}" if q['evidence'] else ''))
    hit = by_q.get(key(msg))
    if not hit: continue
    path, ph = hit.pop(0) if len(hit) > 1 else hit[0]
    rows.append((r, path, ph))
def pct(v, p): v = sorted(v); return v[min(len(v) - 1, int(round(p * (len(v) - 1))))]
def show(name, v): print(f'| {name} | {st.median(v)/1000:.1f} s | {pct(v,.9)/1000:.1f} s | {st.mean(v)/1000:.1f} s |')
print(f'joined {len(rows)}/{len(R)} questions; paths:', {p: sum(1 for _, x, _ in rows if x == p) for p in {x for _, x, _ in rows}})
eng = [(r, ph) for r, p, ph in rows if p == 'engine']
g = lambda ph, *k: sum(ph.get(x, 0) for x in k)
print('\n| Phase (engine-answered questions, n=%d) | Median | p90 | Mean |\n|---|---|---|---|' % len(eng))
for name, keys in [('Route (intent)', ['route']), ('Schema linking', ['engine_catalog', 'engine_link']), ('SQL candidates + run + vote', ['engine_candidates']),
                   ('Summary text', ['engine_summary']), ('Chart selection', ['chart']), ('Lineage + save thread', ['lineage_save', 'finalize'])]:
    show(name, [g(ph, *keys) for _, ph in eng])
print('\n| Cumulative time to … (engine-answered) | Median | p90 | Mean |\n|---|---|---|---|')
Q = ['route', 'engine_catalog', 'engine_link', 'engine_candidates']
show('SQL + rows (query only)', [g(ph, *Q) for _, ph in eng])
show('+ summary', [g(ph, *Q, 'engine_summary') for _, ph in eng])
show('+ chart selection', [g(ph, *Q, 'engine_summary', 'chart') for _, ph in eng])
show('server total (+ lineage/save)', [ph['total'] for _, ph in eng])
show('client end-to-end (harness)', [r['secs'] * 1000 for r, _ in eng])
print('\nAll questions, client end-to-end:'); print('| | Median | p90 | Mean |\n|---|---|---|---|'); show('ValuePulse (all paths)', [r['secs'] * 1000 for r in R])
show('ValuePulse query-only (all paths: route + engine phases, or full server time when not engine)', [g(ph, *Q) if p == 'engine' else ph['total'] for _, p, ph in rows])
if len(sys.argv) > 3:
    A = [json.loads(l) for l in open(sys.argv[3])]; show('Auto Ontology (client end-to-end)', [a['secs'] * 1000 for a in A])
