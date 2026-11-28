import csv
from io import StringIO
from fastapi.testclient import TestClient
from flybarservice.api import app
from flybarservice.profile import flybar_BASE_CAPACITY


def test_api_runs_full_business_document(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    flybar_client=TestClient(app)
    assert flybar_client.get('/health').json()['status']=='ok'
    before=flybar_client.get('/api/plan').json()['report']
    assert before['summary']['used']>0
    assert before['evidence']['validation']['count']>25
    flybar_response=flybar_client.post('/api/preview',json={'capacity':0})
    assert flybar_response.status_code==200
    after=flybar_response.json()['report']
    assert after['summary']['used']==0
    assert flybar_response.json()['comparison']['changed']
    flybar_first=before['queue'][0]['reference']
    assert flybar_client.get('/api/records/'+flybar_first).json()['reference']==flybar_first
    assert flybar_client.get('/api/records/not-found').status_code==404
    flybar_rejected=flybar_client.get('/api/rejections').json()['rows']
    assert len(flybar_rejected)==before['evidence']['source']['rejected']
    flybar_csv_result=flybar_client.get('/api/export?capacity=0')
    rows=list(csv.DictReader(StringIO(flybar_csv_result.content.decode('utf-8-sig'))))
    assert len(rows)==after['summary']['total'] and sum(int(row['units']) for row in rows)==0
    payload={'capacity':0,'unavailable':[],'fingerprint':after['fingerprint'],'operator':'验收复核员',
             'key':'check-end-to-end','expected_revision':0}
    flybar_issue=flybar_client.post('/api/issue',json=payload)
    assert flybar_issue.status_code==201 and flybar_issue.json()['revision']==1
    assert flybar_client.post('/api/issue',json=payload).status_code==200
    assert flybar_client.post('/api/issue',json={**payload,'capacity':flybar_BASE_CAPACITY}).status_code==409
    assert flybar_client.get('/api/issued/1').json()==flybar_issue.json()


def test_diagnostics_and_records_cite_same_training_window(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    flybar_client=TestClient(app)
    reference=flybar_client.get('/api/plan').json()['report']['queue'][0]['reference']
    flybar_detail=flybar_client.get('/api/records/'+reference).json()
    assert {row['field'] for row in flybar_detail['measurement_bounds']}=={row['field'] for row in flybar_detail['signals']}
    flybar_horizon=flybar_client.get('/api/diagnostics').json()
    assert sum(row['observed'] for row in flybar_horizon['residuals']['bands'])>25
    assert len(flybar_horizon['area_impact'])==3
    assert flybar_horizon['capacity_sensitivity'][0]['capacity']==0
    assert flybar_horizon['timeline']['queued']==flybar_horizon['outlier_reasons']['items']
