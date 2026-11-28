from io import StringIO
import csv
import pytest
from flybarservice.workflow import flybar_DEFAULT_INPUT
from flybarservice.rigging_sheet.service import flybar_reconcile_delivery
from flybarservice.rigging_sheet.parser import number,flybar_timestamp,flybar_InvalidRow


def test_delivery_conservation():
    flybar_result = flybar_reconcile_delivery(flybar_DEFAULT_INPUT.read_bytes())
    assert flybar_result.reconciles
    assert flybar_result.delivery_count > 220
    assert len(flybar_result.digest) == 64
    assert len({flybar_entry.identity() for flybar_entry in flybar_result.rows}) == len(flybar_result.rows)


def test_revision_collision_quarantines_both():
    # TRAP-14
    flybar_batch = flybar_reconcile_delivery(flybar_DEFAULT_INPUT.read_bytes())
    flybar_conflicts = [row for row in flybar_batch.rejected if row.reason=='REVISION_CONFLICT']
    assert len(flybar_conflicts)==2
    assert flybar_conflicts[0].reference==flybar_conflicts[1].reference
    assert all(flybar_entry.reference!=flybar_conflicts[0].reference for flybar_entry in flybar_batch.rows)


def test_duplicate_is_not_a_conflict():
    flybar_batch = flybar_reconcile_delivery(flybar_DEFAULT_INPUT.read_bytes())
    flybar_duplicate = next(row for row in flybar_batch.rejected if row.reason=='REDELIVERY')
    flybar_winning = [row for row in flybar_batch.rows if row.reference==flybar_duplicate.reference]
    assert len(flybar_winning)==1 and flybar_winning[0].row<flybar_duplicate.row


def test_flexible_number_with_strict_groups():
    assert number('１,２３０.５','reading')==1230.5
    with pytest.raises(flybar_InvalidRow,match='reading'):
        number('1,2','reading')
    with pytest.raises(flybar_InvalidRow) as flybar_error:
        number('NaN','outcome')
    assert flybar_error.value.code=='NONFINITE_READING'


def test_explicit_offset_and_clock_order():
    assert flybar_timestamp('2025-04-08T08:00+08:00','received')==flybar_timestamp('2025-04-08T00:00Z','received')
    with pytest.raises(flybar_InvalidRow) as flybar_error:
        flybar_timestamp('2025-04-08T08:00','received')
    assert flybar_error.value.code=='BAD_TIMESTAMP'


def test_empty_schema_is_a_delivery_error():
    with pytest.raises(ValueError,match='列缺失'):
        flybar_reconcile_delivery(b'unknown\n')


def test_reordered_header_preserves_payloads():
    source=list(csv.reader(StringIO(flybar_DEFAULT_INPUT.read_text(encoding='utf-8-sig'))))[:9]
    flybar_stream=StringIO(newline='')
    csv.writer(flybar_stream).writerows([flybar_entry[::-1] for flybar_entry in source])
    flybar_reversed_batch=flybar_reconcile_delivery(flybar_stream.getvalue().encode())
    flybar_compare=StringIO(newline='')
    csv.writer(flybar_compare).writerows(source)
    flybar_original=flybar_reconcile_delivery(flybar_compare.getvalue().encode())
    assert [flybar_entry.payload() for flybar_entry in flybar_reversed_batch.rows]==[flybar_entry.payload() for flybar_entry in flybar_original.rows]


def test_utf8_bom_repeated_header_has_own_reason():
    flybar_delivery = flybar_reconcile_delivery(flybar_DEFAULT_INPUT.read_bytes())
    flybar_repeated = [flybar_entry for flybar_entry in flybar_delivery.rejected if flybar_entry.reason=='REPEATED_HEADER']
    assert len(flybar_repeated)==1
    assert flybar_repeated[0].row==flybar_delivery.delivery_count+1
    assert flybar_repeated[0].reference==''


def test_legacy_export_is_readable():
    flybar_original = flybar_DEFAULT_INPUT.read_text(encoding='utf-8-sig')
    expected = flybar_reconcile_delivery(flybar_original.encode('utf-8'))
    flybar_legacy = flybar_reconcile_delivery(flybar_original.encode('gb18030'))
    assert flybar_legacy.rows==expected.rows
    assert flybar_legacy.rejected==expected.rejected
    assert flybar_legacy.digest!=expected.digest


def test_event_receipt_protection():
    with flybar_DEFAULT_INPUT.open(encoding='utf-8-sig',newline='') as source:
        flybar_cols,flybar_entry = [next(flybar_feed) for flybar_feed in [csv.reader(source),csv.reader(source)]]
    flybar_entry[3]='2020-04-08T00:00Z'
    flybar_output=StringIO(newline='')
    csv.writer(flybar_output).writerows([flybar_cols,flybar_entry])
    flybar_result=flybar_reconcile_delivery(flybar_output.getvalue().encode())
    assert flybar_result.rejected[0].reason=='RECEIVED_BEFORE_EVENT'
    assert flybar_result.reconciles and not flybar_result.rows
