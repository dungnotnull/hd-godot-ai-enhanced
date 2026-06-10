import pytest
from agent.main import app

@pytest.fixture
def client:
    return app.test_client()

def test_health(client):
    resp = client.get('/health')
    assert resp.status_code == 200
    assert resp.json['status'] == 'ok'
