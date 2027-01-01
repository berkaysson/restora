"""/documents/{id}/edits keeps the user's edits apart from the OCR result."""

import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import database
from api.dependencies import get_repository
from api.routers.documents import router
from domain.entities.document import Document
from domain.entities.page import Page
from domain.value_objects.ocr_result import LayoutData, OCRResult

EDITS = {
    "hidden_labels": ["PageFooter"],
    "pages": {
        "1": {"lines": {"0": "Çığır açan şövalye"}, "deleted_lines": [2], "hidden_labels": []},
        "2": {"lines": {}, "deleted_lines": [], "hidden_labels": ["Picture"]},
    },
}
NO_EDITS = {"hidden_labels": [], "pages": {}}


@pytest.fixture
def client(sqlite_repo) -> TestClient:
    page = Page(document_id="job-1", page_number=1)
    page.mark_as_completed(
        "uploads/job-1/pages/page_001.png",
        OCRResult("Cigir acan", 0.8, 1.0),
        LayoutData(width=10, height=10, lines=[{"text": "Cigir acan"}]),
    )
    for job_id in ("job-1", "job-2"):
        sqlite_repo.save(
            Document(id=job_id, filename="kitap.pdf", total_pages=2, file_path="/x/kitap.pdf")
        )
    sqlite_repo.save_page(page)

    # Not main.app: its startup would launch the OCR worker.
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_repository] = lambda: sqlite_repo
    return TestClient(app)


def test_document_without_edits_has_empty_edits(client):
    response = client.get("/documents/job-1/edits")

    assert response.status_code == 200
    assert response.json() == NO_EDITS


def test_saved_edits_come_back(client, sqlite_repo):
    assert client.put("/documents/job-1/edits", json=EDITS).status_code == 204

    sqlite_repo.close()  # as after a restart: read from the file, not from memory
    assert client.get("/documents/job-1/edits").json() == EDITS
    assert client.get("/documents/job-2/edits").json() == NO_EDITS


def test_page_numbers_can_be_higher_than_the_page_count(client):
    """Selected pages keep their numbers: pages 5 and 9 are a 2-page document."""
    edits = {"hidden_labels": [], "pages": {"9": EDITS["pages"]["1"]}}

    assert client.put("/documents/job-1/edits", json=edits).status_code == 204
    assert client.get("/documents/job-1/edits").json() == edits


def test_saving_replaces_the_earlier_edits(client):
    client.put("/documents/job-1/edits", json=EDITS)
    client.put("/documents/job-1/edits", json=NO_EDITS)

    assert client.get("/documents/job-1/edits").json() == NO_EDITS


def test_edits_do_not_change_the_ocr_result(client):
    before = client.get("/documents/job-1/pages").json()
    client.put("/documents/job-1/edits", json=EDITS)

    assert client.get("/documents/job-1/pages").json() == before


def test_edits_survive_the_document_being_saved_again(client, sqlite_repo):
    """Reprocessing saves the whole document."""
    client.put("/documents/job-1/edits", json=EDITS)
    sqlite_repo.save(sqlite_repo.get_by_id("job-1"))

    assert client.get("/documents/job-1/edits").json() == EDITS


def test_deleting_the_document_deletes_its_edits(client, sqlite_repo, sqlite_db):
    client.put("/documents/job-1/edits", json=EDITS)
    sqlite_repo.delete("job-1")

    conn = sqlite3.connect(sqlite_db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM document_edits").fetchone()[0] == 0
    finally:
        conn.close()


def test_unknown_document_is_404(client):
    assert client.get("/documents/yok/edits").status_code == 404
    assert client.put("/documents/yok/edits", json=EDITS).status_code == 404


@pytest.mark.parametrize(
    "pages",
    [
        {"0": {}},
        {"1": {"deleted_lines": [-1]}},
        {"1": {"lines": {"-1": "x"}}},
    ],
)
def test_impossible_pages_and_lines_are_rejected(client, pages):
    response = client.put("/documents/job-1/edits", json={"pages": pages})

    assert response.status_code == 400
    assert client.get("/documents/job-1/edits").json() == NO_EDITS


def test_existing_database_gets_the_table(client, sqlite_db):
    """A database from before this feature keeps its documents."""
    conn = sqlite3.connect(sqlite_db)
    conn.execute("DROP TABLE document_edits")
    conn.commit()
    conn.close()

    database.init_db()

    assert client.put("/documents/job-1/edits", json=EDITS).status_code == 204
    assert client.get("/documents/job-1").json()["filename"] == "kitap.pdf"
