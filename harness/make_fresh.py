import os
"""200 BIRD dev questions never used in any run here (not in split_bird_400 / split_bird_pg), same 10 databases,
proportional by database, fixed seed; gold rows from BIRD's SQLite databases (queries over 20 s are dropped)."""
import json, random, sqlite3, collections, time, threading
D = os.environ.get('BIRD_DB_DIR', 'bird/dev_databases') + '/'
dev = json.load(open(os.environ.get('BIRD_DEV_JSON', 'bird/dev.json')))
s4 = json.load(open('split_bird_400.json'))['questions']; spg = json.load(open('split_bird_pg.json'))['questions']
used = {q['question_id'] for q in s4 + spg}; dbs = {q['db_id'] for q in s4}
pool = [q for q in dev if q['question_id'] not in used and q['db_id'] in dbs]
rnd = random.Random(20261210); by = collections.defaultdict(list)
for q in pool: by[q['db_id']].append(q)
pick = []
for db, qs in sorted(by.items()):
    rnd.shuffle(qs); pick += qs[:round(260 * len(qs) / len(pool))]   # extra, some gold queries get dropped
gold, keep = {}, []
for q in pick:
    if len(keep) >= 200 and False: break
    c = sqlite3.connect(f"file:{D}{q['db_id']}/{q['db_id']}.sqlite?mode=ro", uri=True)
    t = threading.Timer(20, c.interrupt); t.start()
    try: rows = [list(r) for r in c.execute(q['SQL']).fetchall()]; gold[str(q['question_id'])] = {'rows': rows}; keep.append(q)
    except Exception as e: pass
    finally: t.cancel(); c.close()
rnd.shuffle(keep); keep = sorted(keep[:200], key=lambda q: q['question_id'])
gold = {str(q['question_id']): gold[str(q['question_id'])] for q in keep}
json.dump({'seed': 20261210, 'note': '200 never-used BIRD dev questions (not in split_bird_400/split_bird_pg), same 10 databases; frozen before any engine change was tested (2026-12-10)', 'questions': keep}, open('split_fresh_200.json', 'w'), indent=1)
json.dump(gold, open('gold_fresh_200.json', 'w'))
print(len(keep), collections.Counter(q['difficulty'] for q in keep), collections.Counter(q['db_id'] for q in keep).most_common())
