from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
from .contracts import flybar_Receipt, flybar_ReplayConflict, flybar_StalePlan
from .wire import flybar_canonical_json, flybar_fingerprint, flybar_export_plan


class flybar_ReceiptStore:
    def __init__(self,path):
        self.path = str(path)
        with closing(self.connect()) as connection:
            connection.execute('''CREATE TABLE IF NOT EXISTS runbook(
                revision INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
                operator TEXT NOT NULL, issued_at TEXT NOT NULL, document TEXT NOT NULL, supersedes TEXT)''')

    def connect(self):
        connection = sqlite3.connect(self.path,timeout=12,isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def hydrate(row):
        if row is None:
            return None
        return flybar_Receipt(row['revision'],row['fingerprint'],row['operator'],row['issued_at'],
                       json.loads(row['document']),row['supersedes'])

    def latest(self):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())

    def revision(self, number):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook WHERE revision=?',(number,)).fetchone())

    def timeline(self):
        with closing(self.connect()) as connection:
            return [dict(row) for row in connection.execute(
                'SELECT revision, fingerprint,operator,issued_at,supersedes FROM runbook ORDER BY revision DESC')]

    def publish(self,key,operator,expected,content):
        operator = operator.strip()
        if not 4 <= len(key) <= 96 or not 1 <= len(operator) <= 64:
            raise ValueError('签发人或重放标识格式错误')
        identity = flybar_fingerprint(content)
        with closing(self.connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            existing = self.hydrate(connection.execute('SELECT * FROM runbook WHERE key=?',(key,)).fetchone())
            if existing:
                if existing.fingerprint != identity or existing.operator != operator:
                    raise flybar_ReplayConflict('重放标识已绑定其他内容')
                return existing, False
            current = self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())
            version = current.revision if current else 0
            if expected != version:
                raise flybar_StalePlan(f'当前签发版本为 {version}')
            issued = datetime.now(timezone.utc).isoformat()
            supersedes = current.fingerprint if current else None
            receipt = flybar_Receipt(version+1,identity,operator,issued,content,supersedes)
            connection.execute('INSERT INTO runbook VALUES (?,?,?,?,?,?,?)',
                               (receipt.revision,key,identity,operator,issued,flybar_canonical_json(content),supersedes))
            return receipt, True


def flybar_verify_receipt_chain(store):
    flybar_index = list(reversed(store.timeline()))
    flybar_previous = None
    flybar_issues = []
    for flybar_counter, flybar_descriptor in enumerate(flybar_index,1):
        row = store.revision(flybar_descriptor['revision'])
        if row.revision!=flybar_counter:
            flybar_issues.append(f'REVISION_GAP:{row.revision}')
        if row.supersedes!=flybar_previous:
            flybar_issues.append(f'SUPERSEDES_MISMATCH:{row.revision}')
        if row.fingerprint!=flybar_fingerprint(row.payload):
            flybar_issues.append(f'PAYLOAD_MISMATCH:{row.revision}')
        flybar_previous = row.fingerprint
    return {'healthy':len(flybar_issues)==0,'versions':len(flybar_index),'last':flybar_previous,'violations':flybar_issues}


def flybar_signed_batch_totals(store,revision):
    from collections import defaultdict
    row = store.revision(revision)
    if row is None:
        return None
    if not {'queue','summary'} <= row.payload.keys():
        raise ValueError('签发回执没有方案清单')
    flybar_numbers = defaultdict(int)
    flybar_state_count = defaultdict(int)
    flybar_references = set()
    for flybar_item in row.payload['queue']:
        if flybar_item['reference'] in flybar_references:
            raise ValueError('签发快照含同号单据')
        flybar_references.add(flybar_item['reference'])
        flybar_numbers[flybar_item['area']] += flybar_item['units']
        flybar_state_count[flybar_item['state']] += 1
    source = row.payload['summary']
    flybar_cons = source['used']==sum(flybar_numbers.values()) and len(flybar_references)==source['total']
    return {'revision':revision,'fingerprint':row.fingerprint,'cleared':flybar_cons,
            'by_area':dict(flybar_numbers),'states':dict(flybar_state_count),'total':len(flybar_references),
            'capacity':source['capacity'],'remaining':source['remaining']}


def flybar_signed_review_queue(store,revision):
    flybar_signed = store.revision(revision)
    if flybar_signed is None:
        return None
    return sorted((flybar_entry for flybar_entry in flybar_signed.payload['queue'] if flybar_entry['state']=='manual'),
                  key=lambda flybar_item:(flybar_item['deadline'],flybar_item['area'],flybar_item['reference']))
