"""/engines: what the settings screen asks for."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.dependencies import get_manage_ocr_engines_use_case
from api.routers.engines import router
from application.use_cases.manage_ocr_engines import ManageOcrEnginesUseCase
from domain.exceptions.business_exceptions import EngineBusyException, UnknownEngineException
from tests.fakes import FakeOCREngine


@pytest.fixture
def engine():
    return FakeOCREngine()


@pytest.fixture
def client(engine):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_manage_ocr_engines_use_case] = lambda: ManageOcrEnginesUseCase(engine)
    return TestClient(app)


def test_list_install_and_remove_answer_with_the_engines(client):
    expected = client.get("/engines").json()
    assert expected["selected"] == "fast"
    assert [option["id"] for option in expected["engines"]] == ["fast"]
    response = client.post("/engines/install", json={"engines": ["fast"]})
    assert (response.status_code, response.json()) == (202, expected)
    assert client.delete("/engines/fast").json() == expected
    assert client.post("/engines/install", json={"engines": []}).status_code == 422


@pytest.mark.parametrize("error, code", [(UnknownEngineException, 404), (EngineBusyException, 409)])
def test_refusals_have_their_own_codes(client, engine, error, code):
    async def refuse(_):
        raise error("no")

    engine.install = engine.remove = refuse
    assert client.post("/engines/install", json={"engines": ["x"]}).status_code == code
    assert client.delete("/engines/x").status_code == code
