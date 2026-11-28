import csv
import io
import math
import unicodedata
from datetime import datetime, timezone
from .contracts import flybar_Record
from ..profile import flybar_FIELDS, flybar_AREA_NAMES, flybar_CLASSIFICATION

flybar_BASE_COLUMNS = ('reference', 'area', 'happened', 'received', 'revision', 'resolved', 'outcome', 'censored')
flybar_SCHEMA = flybar_BASE_COLUMNS + tuple(field[0] for field in flybar_FIELDS)

class flybar_InvalidRow(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def flybar_timestamp(value, field):
    try:
        flybar_result = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        if flybar_result.utcoffset() is None:
            raise ValueError('offset missing')
    except ValueError as flybar_error:
        raise flybar_InvalidRow('BAD_TIMESTAMP', field) from flybar_error
    return flybar_result.astimezone(timezone.utc)


def number(value, field):
    flybar_normalized = unicodedata.normalize('NFKC', value).strip()
    if ',' in flybar_normalized:
        flybar_groups = flybar_normalized.partition('.')[0].split(',')
        if not (1 <= len(flybar_groups[0].lstrip('-+')) <= 3 and all(len(g) == 3 for g in flybar_groups[1:])):
            raise flybar_InvalidRow('BAD_NUMBER', field)
    try:
        flybar_result = float(flybar_normalized.replace(',', ''))
    except ValueError as flybar_error:
        raise flybar_InvalidRow('BAD_NUMBER', field) from flybar_error
    if not math.isfinite(flybar_result):
        raise flybar_InvalidRow('NONFINITE_READING', field)
    return flybar_result


def flybar_decode(payload):
    for flybar_encoding in ('utf-8-sig', 'gb18030'):
        try:
            return payload.decode(flybar_encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError('无法读取交付文件编码')


def flybar_parse_rows(payload):
    rows = csv.reader(io.StringIO(flybar_decode(payload), newline=''), strict=True)
    try:
        header = tuple(next(rows, ()))
        if len(set(header)) != len(header) or set(header) != set(flybar_SCHEMA):
            raise ValueError('交付文件列缺失、重复或未知')
        for row, values in enumerate(rows, 2):
            yield row, header, values
    except csv.Error as flybar_error:
        raise ValueError(f'CSV 格式错误，物理行 {rows.line_num}') from flybar_error


def flybar_parse_ticket(row, header, values):
    if len(values) != len(header):
        raise flybar_InvalidRow('COLUMN_COUNT', str(len(values)))
    raw = dict(zip(header, values, strict=True))
    reference = raw['reference'].strip()
    if not reference or len(reference) > 48 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in reference):
        raise flybar_InvalidRow('BAD_REFERENCE', reference[:48])
    area = raw['area'].strip()
    if area not in flybar_AREA_NAMES:
        raise flybar_InvalidRow('UNKNOWN_AREA', area)
    flybar_happened = flybar_timestamp(raw['happened'], 'happened')
    flybar_received = flybar_timestamp(raw['received'], 'received')
    if flybar_received < flybar_happened:
        raise flybar_InvalidRow('RECEIVED_BEFORE_EVENT', reference)
    flybar_rev = raw['revision'].strip()
    if not flybar_rev.isascii() or not flybar_rev.isdecimal() or not 1 <= int(flybar_rev) <= 9999:
        raise flybar_InvalidRow('BAD_REVISION', reference)
    flybar_resolved = flybar_timestamp(raw['resolved'], 'resolved') if raw['resolved'].strip() else None
    flybar_outcome = number(raw['outcome'], 'outcome') if raw['outcome'].strip() else None
    if flybar_resolved is not None and flybar_resolved < flybar_happened:
        raise flybar_InvalidRow('OUTCOME_BEFORE_EVENT', reference)
    if (flybar_resolved is None) != (flybar_outcome is None):
        raise flybar_InvalidRow('UNPAIRED_OUTCOME', reference)
    if raw['censored'] not in ('0', '1') or (raw['censored'] == '1' and (flybar_CLASSIFICATION or flybar_outcome is None)):
        raise flybar_InvalidRow('BAD_CENSORING', reference)
    if flybar_outcome is not None and (flybar_outcome < 0 or (flybar_CLASSIFICATION and flybar_outcome not in (0., 1.))):
        raise flybar_InvalidRow('OUTCOME_RANGE', reference)
    readings = flybar_parse_readings(raw)
    return flybar_Record(reference, area, flybar_happened, flybar_received, int(flybar_rev), flybar_resolved, flybar_outcome, readings, row, raw['censored']=='1')


def flybar_parse_readings(raw):
    flybar_cycles = number(raw['cycles'], 'cycles')
    if not 0 <= flybar_cycles <= 344:
        raise flybar_InvalidRow("READING_RANGE", '日内启停次数')
    flybar_travel = number(raw['travel'], 'travel')
    if not 0 <= flybar_travel <= 440:
        raise flybar_InvalidRow("READING_RANGE", '当日累计行程')
    flybar_imbalance = number(raw['imbalance'], 'imbalance')
    if not 0 <= flybar_imbalance <= 176:
        raise flybar_InvalidRow("READING_RANGE", '力矩偏差')
    flybar_rehearsal_gap = number(raw['rehearsal_gap'], 'rehearsal_gap')
    if not 0 <= flybar_rehearsal_gap <= 336:
        raise flybar_InvalidRow("READING_RANGE", '排练间隙')
    return flybar_cycles, flybar_travel, flybar_imbalance, flybar_rehearsal_gap
