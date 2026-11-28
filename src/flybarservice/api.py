from functools import lru_cache
from pathlib import Path
import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .workflow import Session,flybar_DEFAULT_INPUT,flybar_DEFAULT_CLOCK
from .profile import flybar_TITLE,flybar_ROLE,flybar_DOCUMENT,flybar_OUTCOME,flybar_UNIT,flybar_ACTION,flybar_HOLD,flybar_BASE_CAPACITY,flybar_CAPACITY_LABEL,flybar_AREA_NAMES,flybar_BRIEF
from .rigging_protocol.service import flybar_ReceiptStore, flybar_export_plan, flybar_verify_receipt_chain, flybar_signed_batch_totals, flybar_signed_review_queue
from .rigging_protocol.contracts import flybar_ReplayConflict, flybar_StalePlan

app = FastAPI(title=flybar_TITLE,description=flybar_BRIEF,version='1.0.0')
flybar_WEB = Path(__file__).with_name('web')
app.mount('/assets',StaticFiles(directory=flybar_WEB),name='assets')

class flybar_Scenario(BaseModel):
    capacity: int = Field(default=flybar_BASE_CAPACITY, strict=True, ge=0, le=5000)
    unavailable: list[str] = Field(default_factory=list, max_length=3)

class flybar_Issue(flybar_Scenario):
    fingerprint: str = Field(min_length=64,max_length=64)
    key: str = Field(min_length=4,max_length=96)
    operator: str = Field(min_length=1,max_length=64)
    expected_revision: int = Field(ge=0)

@lru_cache(maxsize=3)
def flybar_from_disk(source,clock,source_mtime,clock_mtime):
    return Session(source,clock)


def current():
    try:
        source = Path(os.environ.get('BATCH_SOURCE',flybar_DEFAULT_INPUT))
        clock = Path(os.environ.get('BATCH_CLOCK',flybar_DEFAULT_CLOCK))
        return flybar_from_disk(source,clock,source.stat().st_mtime_ns,clock.stat().st_mtime_ns)
    except (OSError,ValueError) as flybar_error:
        raise HTTPException(status_code=422,detail=str(flybar_error)) from flybar_error


def flybar_storage():
    flybar_destination = Path(os.environ.get('DECISION_LOG','state/receipts.db'))
    flybar_destination.parent.mkdir(parents=True,exist_ok=True)
    return flybar_ReceiptStore(flybar_destination)


def flybar_preview(session,scenario):
    try:
        return session.document(scenario.capacity,scenario.unavailable)
    except ValueError as flybar_error:
        raise HTTPException(status_code=422,detail=str(flybar_error)) from flybar_error

@app.get('/',response_class=HTMLResponse,include_in_schema=False)
def flybar_workbench():
    return (flybar_WEB/'index.html').read_text(encoding='utf-8')

@app.get('/health')
def flybar_health():
    return {'status':'ok','project':'flybarservice'}

@app.get('/api/catalog')
def flybar_catalog():
    return {'title':flybar_TITLE,'role':flybar_ROLE,'document':flybar_DOCUMENT,'outcome':flybar_OUTCOME,'unit':flybar_UNIT,'action':flybar_ACTION,
            'hold':flybar_HOLD,'capacity':flybar_BASE_CAPACITY,'capacity_label':flybar_CAPACITY_LABEL,'areas':flybar_AREA_NAMES,'brief':flybar_BRIEF}

@app.get('/api/plan')
def flybar_active_plan():
    report = current().document()
    flybar_latest = flybar_storage().latest()
    return {'report':report,'revision':flybar_latest.revision if flybar_latest else 0}

@app.post('/api/preview')
def scenario(request:flybar_Scenario):
    session = current()
    return {'report':flybar_preview(session,request),'comparison':session.difference(request.capacity,request.unavailable)}

@app.get('/api/records/{reference}')
def flybar_record(reference:str):
    try:
        return current().explain(reference)
    except KeyError as flybar_error:
        raise HTTPException(status_code=404,detail='本批没有该单据') from flybar_error

@app.get('/api/evidence')
def flybar_evidence():
    return current().evidence()

@app.get('/api/diagnostics')
def flybar_diagnostics():
    return current().diagnostics()

@app.get('/api/rejections')
def flybar_rejections():
    return {'rows':current().rejection_manifest()}

@app.get('/api/export')
def flybar_file_export(capacity:Annotated[int,Query(ge=0,le=5000)]=flybar_BASE_CAPACITY,
                unavailable:Annotated[list[str] | None,Query()]=None):
    try:
        key,plan,_ = current().preview(capacity,unavailable or ())
    except ValueError as flybar_error:
        raise HTTPException(status_code=422,detail=str(flybar_error)) from flybar_error
    flybar_file = flybar_export_plan(plan,key)
    return Response(flybar_file.contents,media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':f'attachment; filename="{flybar_file.filename}"','X-Content-SHA256':flybar_file.sha256})

@app.post('/api/issue')
def flybar_issue(request:flybar_Issue):
    report = flybar_preview(current(),request)
    if report['fingerprint']!=request.fingerprint:
        raise HTTPException(status_code=409,detail='预览已变更，请重算后签发')
    try:
        flybar_entry,flybar_created = flybar_storage().publish(request.key,request.operator,request.expected_revision,report)
    except (flybar_StalePlan,flybar_ReplayConflict) as flybar_error:
        raise HTTPException(status_code=409,detail=str(flybar_error)) from flybar_error
    except ValueError as flybar_error:
        raise HTTPException(status_code=422,detail=str(flybar_error)) from flybar_error
    return JSONResponse(flybar_entry.public(),status_code=201 if flybar_created else 200)

@app.get('/api/issued')
def flybar_signed_index():
    flybar_book = flybar_storage()
    return {'history':flybar_book.timeline(),'integrity':flybar_verify_receipt_chain(flybar_book)}

@app.get('/api/issued/{revision}/review')
def flybar_signed_review(revision:int):
    flybar_tasks=flybar_signed_review_queue(flybar_storage(),revision)
    if flybar_tasks is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return {'review':flybar_tasks}

@app.get('/api/issued/{revision}/totals')
def flybar_signed_totals(revision:int):
    flybar_result=flybar_signed_batch_totals(flybar_storage(),revision)
    if flybar_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return flybar_result

@app.get('/api/issued/{revision}')
def flybar_signed_revision(revision:int):
    flybar_result=flybar_storage().revision(revision)
    if flybar_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return flybar_result.public()
