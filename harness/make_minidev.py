import os
"""BIRD Mini-Dev (500) as a split + gold rows from BIRD's SQLite databases (the set AskData's paper reports on)."""
import json, sqlite3, threading
D = os.environ.get('BIRD_DB_DIR', 'bird/dev_databases') + '/'
m = json.load(open(os.environ.get('MINIDEV_JSON', 'bird/mini_dev_sqlite.json')))
gold, bad = {}, []
for q in m:
    c = sqlite3.connect(f"file:{D}{q['db_id']}/{q['db_id']}.sqlite?mode=ro", uri=True)
    t = threading.Timer(120, c.interrupt); t.start()
    try: gold[str(q['question_id'])] = {'rows': [list(r) for r in c.execute(q['SQL']).fetchall()]}
    except Exception as e: bad.append((q['question_id'], str(e)[:80]))
    finally: t.cancel(); c.close()
json.dump({'seed': None, 'note': 'BIRD Mini-Dev 500 (official), SQLite gold', 'questions': m}, open('split_minidev.json', 'w'), indent=1)
json.dump(gold, open('gold_minidev.json', 'w'))
print(len(gold), 'gold;', 'failed', bad)
