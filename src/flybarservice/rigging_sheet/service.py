from collections import defaultdict
from hashlib import sha256
from .contracts import flybar_ImportBatch, flybar_Rejection
from .parser import flybar_InvalidRow, flybar_parse_rows, flybar_parse_ticket


def flybar_reconcile_delivery(payload):
    flybar_indexed = defaultdict(list)
    flybar_quarantine = []
    flybar_delivery_count = 0
    for row, header, values in flybar_parse_rows(payload):
        flybar_delivery_count += 1
        if tuple(values) == header:
            flybar_quarantine.append(flybar_Rejection(row, '', 'REPEATED_HEADER', '交付文件分段表头'))
            continue
        flybar_candidate = values[header.index('reference')] if len(values) == len(header) else ''
        try:
            flybar_record = flybar_parse_ticket(row, header, values)
        except flybar_InvalidRow as flybar_error:
            flybar_quarantine.append(flybar_Rejection(row, flybar_candidate[:48], flybar_error.code, str(flybar_error)))
        else:
            flybar_indexed[flybar_record.identity()].append(flybar_record)
    flybar_accepted = []
    for key, flybar_versions in sorted(flybar_indexed.items()):
        flybar_branches = {flybar_item.payload() for flybar_item in flybar_versions}
        if len(flybar_branches) == 1:
            flybar_accepted.append(flybar_versions[0])
            flybar_rejected = flybar_versions[1:]
            code = 'REDELIVERY'
        else:
            flybar_rejected = flybar_versions
            code = 'REVISION_CONFLICT'
        for flybar_record in flybar_rejected:
            flybar_quarantine.append(flybar_Rejection(flybar_record.row, key[0], code, f'修订 {key[1]}'))
    flybar_result = flybar_ImportBatch(tuple(flybar_accepted), tuple(sorted(flybar_quarantine, key=lambda flybar_item: flybar_item.row)),
                         flybar_delivery_count, sha256(payload).hexdigest())
    if not flybar_result.reconciles:
        raise ValueError('导入笔数未对平')
    return flybar_result
