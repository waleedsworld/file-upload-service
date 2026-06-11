import hashlib
import io
import os
import shutil
import tempfile

import pytest

import app as app_module


@pytest.fixture
def client(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(app_module, "UPLOAD_FOLDER", str(upload_dir))
    app_module.app.config["UPLOAD_FOLDER"] = str(upload_dir)
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.get_json()["status"] == "healthy"


def test_upload_and_list(client):
    data = {"file": (io.BytesIO(b"hello there"), "note.txt")}
    r = client.post("/upload", data=data, content_type="multipart/form-data")
    assert r.status_code == 200
    body = r.get_json()
    assert body["success"] is True
    assert body["filename"] == "note.txt"
    assert body["size"] == 11
    assert body["size_human"].endswith("B")

    listing = client.get("/api/files").get_json()
    assert listing["count"] == 1
    assert listing["files"][0]["filename"] == "note.txt"


def test_upload_no_file(client):
    r = client.post("/upload", data={}, content_type="multipart/form-data")
    assert r.status_code == 400


def test_duplicate_names_get_suffixed(client):
    for _ in range(2):
        client.post(
            "/upload",
            data={"file": (io.BytesIO(b"x"), "dup.txt")},
            content_type="multipart/form-data",
        )
    names = {f["filename"] for f in client.get("/api/files").get_json()["files"]}
    assert "dup.txt" in names
    assert "dup_1.txt" in names


def test_download_and_delete(client):
    client.post(
        "/upload",
        data={"file": (io.BytesIO(b"payload"), "doc.txt")},
        content_type="multipart/form-data",
    )
    got = client.get("/files/doc.txt")
    assert got.status_code == 200
    assert got.data == b"payload"

    deleted = client.delete("/files/doc.txt")
    assert deleted.status_code == 200
    assert client.get("/files/doc.txt").status_code == 404


def test_upload_returns_sha256(client):
    payload = b"integrity matters"
    r = client.post(
        "/upload",
        data={"file": (io.BytesIO(payload), "chk.txt")},
        content_type="multipart/form-data",
    )
    body = r.get_json()
    assert body["sha256"] == hashlib.sha256(payload).hexdigest()


def test_file_detail_endpoint(client):
    payload = b"detail me"
    client.post(
        "/upload",
        data={"file": (io.BytesIO(payload), "one.txt")},
        content_type="multipart/form-data",
    )
    r = client.get("/api/files/one.txt")
    assert r.status_code == 200
    body = r.get_json()
    assert body["filename"] == "one.txt"
    assert body["sha256"] == hashlib.sha256(payload).hexdigest()

    assert client.get("/api/files/missing.txt").status_code == 404


def test_stats_endpoint(client):
    client.post(
        "/upload",
        data={"file": (io.BytesIO(b"abc"), "a.txt")},
        content_type="multipart/form-data",
    )
    client.post(
        "/upload",
        data={"file": (io.BytesIO(b"defgh"), "b.txt")},
        content_type="multipart/form-data",
    )
    stats = client.get("/api/stats").get_json()
    assert stats["count"] == 2
    assert stats["total_bytes"] == 8
    assert stats["total_human"] == "8 B"
    assert stats["by_type"]["text"]["count"] == 2
    assert stats["by_type"]["text"]["bytes"] == 8


def test_human_size():
    assert app_module.human_size(500) == "500 B"
    assert app_module.human_size(1536) == "1.5 KB"
    assert app_module.human_size(5 * 1024 * 1024) == "5.0 MB"
