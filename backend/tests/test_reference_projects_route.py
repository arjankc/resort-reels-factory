from fastapi.testclient import TestClient
from backend.config import Settings
from backend.main import create_app


def test_list_reference_projects_not_shadowed_by_ref_id(tmp_path):
    """GET /api/references/projects must not be captured by /{ref_id}='projects'."""
    cfg = Settings(DATA_DIR=str(tmp_path / 'data'), AI_PROVIDER='offline_template')
    with TestClient(create_app(cfg)) as client:
        res = client.get('/api/references/projects')
        assert res.status_code == 200, res.text
        assert isinstance(res.json(), list)
