import csv
import io
import json
from hashlib import sha256
from .contracts import flybar_Export


def flybar_canonical_json(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


def flybar_fingerprint(payload):
    return sha256(flybar_canonical_json(payload).encode()).hexdigest()


def flybar_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'"+value
    return value


def flybar_export_plan(plan, reference):
    flybar_buffer = io.StringIO(newline='')
    flybar_writer = csv.writer(flybar_buffer,lineterminator='\r\n')
    flybar_writer.writerow(['reference','area','prediction','lower','upper','revision','state','units','resolution'])
    for flybar_entry in plan.queue:
        flybar_item = flybar_entry.candidate
        flybar_writer.writerow([flybar_cell(flybar_item.reference),flybar_cell(flybar_item.area),flybar_item.prediction,*flybar_item.band,flybar_item.source_revision,
                         flybar_entry.state,flybar_entry.units,'|'.join(flybar_entry.resolution)])
    flybar_contents = flybar_buffer.getvalue().encode('utf-8-sig')
    return flybar_Export(flybar_contents,'flybarservice-'+reference[:12]+'.csv',sha256(flybar_contents).hexdigest(),len(plan.queue))
