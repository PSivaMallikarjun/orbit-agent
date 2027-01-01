import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

DB = Path(__file__).with_name('orbit.sqlite3')


def summarize(text):
    lines = [s.strip() for s in re.findall(r'[^.!?\n]+[.!?]*', text) if s.strip()]
    tokens = [re.findall(r'\w{3,}', line.lower()) for line in lines]
    counts = Counter(word for row in tokens for word in row)

    def score(i):
        return sum(counts[w] for w in set(tokens[i])) / max(1, len(tokens[i]))**0.5

    best = sorted(range(len(lines)), key=score, reverse=True)[:2]
    return ' '.join(lines[i] for i in sorted(best))


def transact(action='state', text=''):
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if action == 'init':
            db.execute('CREATE TABLE IF NOT EXISTS wallet (enabled INTEGER, credit INTEGER)')
            db.execute('INSERT INTO wallet SELECT 1,20 WHERE NOT EXISTS (SELECT 1 FROM wallet)')
            db.execute('''CREATE TABLE IF NOT EXISTS jobs
                        (id INTEGER PRIMARY KEY, document TEXT, cost INTEGER,
                         output TEXT, income INTEGER DEFAULT 0)''')
        elif action == 'queue':
            if not isinstance(text, str) or not re.search(r'[^.!?\s]', text):
                raise ValueError('Enter a document first.')
            text = text.strip()
            cost = 10 * ((len(text)+999)//1000)
            if cost >= 50:
                raise ValueError('Declined. Use up to 4,000 characters for a positive margin.')
            db.execute('INSERT INTO jobs(document,cost) VALUES (?,?)', (text,cost))
        elif action in ('resume','pause'):
            db.execute('UPDATE wallet SET enabled=?', (action=='resume',))
        elif action == 'fund':
            db.execute('UPDATE wallet SET credit=credit+100')
        elif action == 'reset':
            db.execute('DELETE FROM jobs')
            db.execute('UPDATE wallet SET enabled=1, credit=20')
        elif action not in ('state','tick'):
            raise ValueError('Invalid action')

        enabled, credit = db.execute('SELECT * FROM wallet').fetchone()
        earned, spent, done = db.execute(
            'SELECT coalesce(sum(income),0), coalesce(sum(cost),0), count(*) FROM jobs WHERE output IS NOT NULL'
        ).fetchone()
        balance = credit + earned - spent
        job = db.execute('SELECT id,document,cost FROM jobs WHERE output IS NULL AND cost<=? ORDER BY cost,id LIMIT 1',
                         (balance,)).fetchone()
        if action == 'tick':
            if enabled and job:
                # Settle both sides together so a restart cannot charge twice.
                db.execute('UPDATE jobs SET output=?, document=NULL, income=50 WHERE id=?',
                           (summarize(job[1]), job[0]))
            return
        pending = db.execute('SELECT count(*) FROM jobs WHERE output IS NULL').fetchone()[0]
        history = [dict(id=i, output=o, c=c) for i,o,c in db.execute(
            'SELECT id,output,cost FROM jobs WHERE output IS NOT NULL ORDER BY rowid DESC LIMIT 100')]
        return dict(job_id=db.execute('SELECT last_insert_rowid()').fetchone()[0] if action=='queue' else None, on=bool(enabled), credit=credit, earned=earned, cost=spent, balance=balance,
                    done=done, pending=pending, affordable=bool(job), log=history)
