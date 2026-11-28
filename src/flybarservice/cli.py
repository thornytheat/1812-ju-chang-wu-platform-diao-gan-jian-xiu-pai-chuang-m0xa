import argparse
import json
from pathlib import Path
from .workflow import Session,flybar_DEFAULT_INPUT,flybar_DEFAULT_CLOCK
from .profile import flybar_BASE_CAPACITY
from .rigging_protocol.service import flybar_export_plan


def flybar_main(arguments=None):
    flybar_command = argparse.ArgumentParser(description='业务单据复演')
    flybar_command.add_argument('--source',type=Path,default=flybar_DEFAULT_INPUT)
    flybar_command.add_argument('--clock',type=Path,default=flybar_DEFAULT_CLOCK)
    flybar_actions = flybar_command.add_subparsers(dest='command',required=True)
    for name in ('evidence','rejections'):
        flybar_actions.add_parser(name)
    for name in ('plan','compare','export'):
        flybar_task = flybar_actions.add_parser(name)
        flybar_task.add_argument('--capacity',type=int,default=flybar_BASE_CAPACITY)
        flybar_task.add_argument('--unavailable',action='append',default=[])
        if name=='export':
            flybar_task.add_argument('destination',type=Path)
    flybar_detail = flybar_actions.add_parser('record')
    flybar_detail.add_argument('reference')
    flybar_config = flybar_command.parse_args(arguments)
    try:
        session = Session(flybar_config.source,flybar_config.clock)
        if flybar_config.command=='evidence':
            report=session.evidence()
        elif flybar_config.command=='rejections':
            report=session.rejection_manifest()
        elif flybar_config.command=='record':
            report=session.explain(flybar_config.reference)
        elif flybar_config.command=='plan':
            report=session.document(flybar_config.capacity,flybar_config.unavailable)
        elif flybar_config.command=='compare':
            report=session.difference(flybar_config.capacity,flybar_config.unavailable)
        else:
            key,plan,_=session.preview(flybar_config.capacity,flybar_config.unavailable)
            flybar_export=flybar_export_plan(plan,key)
            flybar_config.destination.write_bytes(flybar_export.contents)
            report={'sha256':flybar_export.sha256,'rows':flybar_export.row_count,'file':str(flybar_config.destination)}
    except (ValueError,KeyError,OSError) as flybar_error:
        flybar_command.exit(2,f'{flybar_error}\n')
    print(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2))

if __name__=='__main__':
    flybar_main()
