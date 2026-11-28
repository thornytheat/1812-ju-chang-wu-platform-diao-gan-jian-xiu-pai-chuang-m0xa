from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from csv import DictReader
from io import StringIO
import pytest
from flybarservice.rigging_protocol.service import flybar_ReceiptStore,flybar_export_plan,flybar_fingerprint
from flybarservice.rigging_protocol.contracts import flybar_StalePlan,flybar_ReplayConflict


def test_delivery_csv_has_exact_count_and_capacity(session):
    key,plan,_=session.preview()
    flybar_result=flybar_export_plan(plan,key)
    rows=list(DictReader(StringIO(flybar_result.contents.decode('utf-8-sig'))))
    assert len(rows)==flybar_result.row_count==len(plan.queue)
    assert sum(int(row['units']) for row in rows)==plan.summary()['used']
    assert sha256(flybar_result.contents).hexdigest()==flybar_result.sha256


def test_issue_is_idempotent_and_versioned(tmp_path):
    store=flybar_ReceiptStore(tmp_path/'book.db')
    flybar_first,flybar_fresh=store.publish('same-key','测试复核员',0,{'slots':9})
    flybar_again,flybar_replayed=store.publish('same-key','测试复核员',0,{'slots':9})
    assert flybar_first==flybar_again and flybar_fresh and not flybar_replayed
    flybar_next_row,_=store.publish('different-key','测试复核员',1,{'slots':10})
    assert flybar_next_row.revision==2 and flybar_next_row.supersedes==flybar_first.fingerprint
    assert store.revision(1)==flybar_first


def test_changed_input_rejects_old_preview(session):
    # TRAP-54
    before,_,_=session.preview()
    flybar_different,_,_=session.preview(0)
    assert before!=flybar_different
    assert before==session.preview()[0]
    assert flybar_fingerprint({'b':2,'a':1})==flybar_fingerprint({'a':1,'b':2})


def test_changed_replay_payload_reports_conflict(tmp_path):
    store=flybar_ReceiptStore(tmp_path/'book.db')
    store.publish('same-key','测试复核员',0,{'slots':9})
    with pytest.raises(flybar_ReplayConflict):
        store.publish('same-key','测试复核员',1,{'slots':15})
    assert len(store.timeline())==1


def test_concurrent_version_collision_never_double_signs(tmp_path):
    store=flybar_ReceiptStore(tmp_path/'book.db')
    def perform(j):
        try:
            return store.publish(f'key-{j}','测试复核员',0,{'candidate':j})[0].revision
        except flybar_StalePlan:
            return None
    with ThreadPoolExecutor(max_workers=3) as flybar_workers:
        flybar_results=list(flybar_workers.map(perform,range(3)))
    assert flybar_results.count(1)==1
    assert len(store.timeline())==1


def test_sql_parameters_keep_operator_text(tmp_path):
    store=flybar_ReceiptStore(tmp_path/'book.db')
    operator="O'Liu / 晚班"
    flybar_result,_=store.publish('safe-idempotency',operator,0,{'sheet':'完整'})
    assert flybar_result.operator==operator
    assert store.latest().payload=={'sheet':'完整'}


def test_signoff_verification_detects_changed_payload(tmp_path):
    from flybarservice.rigging_protocol.service import flybar_verify_receipt_chain
    store=flybar_ReceiptStore(tmp_path/'book.db')
    flybar_original,_=store.publish('version-one','测试复核员',0,{'slots':9})
    store.publish('version-two','测试复核员',1,{'slots':10})
    assert flybar_verify_receipt_chain(store)['healthy']
    from contextlib import closing
    with closing(store.connect()) as flybar_conn:
        flybar_conn.execute('UPDATE runbook SET document=? WHERE revision=?',('{"slots":11}',flybar_original.revision))
    flybar_audit=flybar_verify_receipt_chain(store)
    assert not flybar_audit['healthy']
    assert flybar_audit['violations']==['PAYLOAD_MISMATCH:1']


def test_signed_report_totals_can_be_replayed(session,tmp_path):
    from flybarservice.rigging_protocol.service import flybar_signed_batch_totals,flybar_signed_review_queue
    store=flybar_ReceiptStore(tmp_path/'book.db')
    flybar_signed=session.document()
    flybar_entry,_=store.publish('docket-check','测试复核员',0,flybar_signed)
    report=flybar_signed_batch_totals(store,flybar_entry.revision)
    assert report['cleared'] and report['total']==flybar_signed['summary']['total']
    assert sum(report['by_area'].values())==flybar_signed['summary']['used']
    flybar_jobs=flybar_signed_review_queue(store,flybar_entry.revision)
    assert all(row['state']=='manual' for row in flybar_jobs)
    assert len(flybar_jobs)==flybar_signed['summary']['states']['manual']
    assert flybar_signed_batch_totals(store,77) is None
    assert flybar_signed_review_queue(store,77) is None
