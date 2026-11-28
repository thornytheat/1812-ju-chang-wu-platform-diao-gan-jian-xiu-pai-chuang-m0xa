import pytest
from flybarservice.workflow import Session

@pytest.fixture(scope='session')
def session():
    return Session()
