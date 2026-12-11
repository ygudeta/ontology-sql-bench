"""BIRD (Postgres copies) head-to-head. usage: run_bird.py ao|vp out.jsonl [qid,qid...]
Both tools get the question + BIRD evidence; predicted SQL runs on local Postgres (5434), gold results come from SQLite."""
import json, sys, time, subprocess, os, re, decimal, datetime
import psycopg, httpx
tool, out_path = sys.argv[1], sys.argv[2]
only = {int(x) for x in sys.argv[3].split(',') if x} if len(sys.argv) > 3 else None
S = json.load(open(os.environ.get('SPLIT', 'split_bird_pg.json')))['questions']
GOLD = json.load(open(os.environ.get('GOLD', 'gold_results.json')))
ENV = {'POSTGRES_USER': os.environ.get('PGUSER', 'postgres'), 'POSTGRES_PASSWORD': os.environ.get('PGPASSWORD', '')}
PRODUCT = json.load(open(os.environ['PRODUCTS'])) if os.environ.get('PRODUCTS') else {'california_schools': 204, 'formula_1': 136, 'thrombosis_prediction': 208}
RUN = os.environ.get('RUN_DIR', 'run')
PAGER = re.compile(r"\s+LIMIT\s+1000\s+OFFSET\s+0\s*;?\s*$", re.I)

def pg(db, sql):
    with psycopg.connect(host='localhost', port=5434, dbname=db, user=ENV['POSTGRES_USER'], password=ENV['POSTGRES_PASSWORD'], autocommit=True) as c:
        c.execute('set statement_timeout=60000'); c.execute('set default_transaction_read_only=on')
        cur = c.execute(sql); return cur.fetchall() if cur.description else []

def norm(v):
    if v is None: return None
    if isinstance(v, bool): return int(v)
    if isinstance(v, (int, float, decimal.Decimal)): return round(float(v), 2)
    if isinstance(v, (datetime.datetime, datetime.date)): return v.isoformat()[:19].replace('T', ' ')
    s = str(v).strip()
    try: return round(float(s), 2)
    except ValueError: return s

def same(g, p):
    return {tuple(norm(x) for x in r) for r in g} == {tuple(norm(x) for x in r) for r in p}

def covers(g, p):
    if len({tuple(r) for r in map(tuple, g)}) != len({tuple(r) for r in map(tuple, p)}) and len(g) != len(p): return False
    if not g: return not p
    pc = [sorted(repr(norm(x)) for x in col) for col in zip(*p)] if p else []
    return all(sorted(repr(norm(x)) for x in col) in pc for col in zip(*g))

def ask_ao(q):
    sql = None; t0 = time.time(); err = None
    try:
        with httpx.stream('POST', 'http://localhost:3001/api/chat/completions', json={'question': q['question'], 'evidence': q['evidence'] or None, 'target_db': q['db_id']}, timeout=600) as r:
            for line in r.iter_lines():
                if not line.startswith('data:'): continue
                d = line[5:].strip()
                if d == '[DONE]': break
                try: d = json.loads(d)
                except Exception: continue
                if d.get('type') in ('sql', 'result'):
                    s = d.get('sql') or (d.get('result') or {}).get('sql') if isinstance(d.get('result'), dict) else d.get('sql')
                    def find(x):
                        if isinstance(x, dict):
                            if isinstance(x.get('sql'), str) and x['sql']: return x['sql']
                            for v in x.values():
                                f = find(v)
                                if f: return f
                        if isinstance(x, list):
                            for v in x:
                                f = find(v)
                                if f: return f
                    sql = find(d) or sql
                if d.get('type') == 'result': break
            if r.status_code != 200: err = f'http {r.status_code}'
    except Exception as e: err = str(e)[:200]
    return sql, time.time() - t0, err

def ask_vp(q):
    msg = q['question'] + (f"\nEvidence: {q['evidence']}" if q['evidence'] else '')
    json.dump([{'question_id': q['question_id'], 'question': msg}], open('q1.json', 'w'))
    t0 = time.time()
    subprocess.run(['node', f'{RUN}/ask_vp.mjs', str(PRODUCT[q['db_id']]), 'q1.json', 'vp_raw.jsonl'], timeout=1500,
                   env={**os.environ, 'VP_RAWDIR': 'raw_vp'}, cwd='.', capture_output=True)
    raw = [json.loads(l) for l in open('vp_raw.jsonl')][-1]
    return (PAGER.sub('', raw['sql']) if raw.get('sql') else None), time.time() - t0, raw.get('err')

os.makedirs('raw_vp', exist_ok=True)
out = open(out_path, 'a')
for q in S:
    if only and q['question_id'] not in only: continue
    t_start = time.time()
    sql, secs, err = (ask_ao if tool == 'ao' else ask_vp)(q)
    t_end = time.time()
    g = GOLD[str(q['question_id'])]['rows']
    rec = {'tool': tool, 'id': q['question_id'], 'db': q['db_id'], 'difficulty': q['difficulty'], 'secs': round(secs, 1), 'sql': sql, 'err': err, 't0': t_start, 't1': t_end}
    if sql:
        try:
            p = pg(q['db_id'], sql); rec.update(ex=same(g, p), covers=covers(g, p), rows=len(p))
        except Exception as e: rec.update(ex=False, covers=False, exec_error=str(e)[:200])
    else: rec.update(ex=False, covers=False)
    out.write(json.dumps(rec, default=str) + '\n'); out.flush()
    print(q['question_id'], q['db_id'], rec['secs'], rec['ex'], rec['covers'], err or rec.get('exec_error', ''), flush=True)
