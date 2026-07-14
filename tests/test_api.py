import io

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


def _upload(client, content, filename):
    return client.post(
        "/upload",
        data={"file": (io.BytesIO(content), filename)},
        content_type="multipart/form-data",
    )


# --- discovery / metadata endpoints -----------------------------------------

def test_api_index_lists_endpoints(client):
    r = client.get("/api")
    assert r.status_code == 200
    body = r.get_json()
    assert body["service"] == "File Upload Service"
    for key in ("upload", "list", "download", "delete"):
        assert key in body["endpoints"]
    assert body["endpoints"]["upload"]["method"] == "POST"
    assert body["endpoints"]["delete"]["method"] == "DELETE"


def test_index_page_renders_html(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.mimetype == "text/html"
    # The template is fed the max size in MB (100 MB default).
    assert b"100" in r.data


def test_empty_listing_when_no_files(client):
    r = client.get("/api/files")
    assert r.status_code == 200
    body = r.get_json()
    assert body["count"] == 0
    assert body["files"] == []


# --- upload validation ------------------------------------------------------

def test_upload_empty_filename_rejected(client):
    r = client.post(
        "/upload",
        data={"file": (io.BytesIO(b"data"), "")},
        content_type="multipart/form-data",
    )
    assert r.status_code == 400
    assert "error" in r.get_json()


def test_upload_reports_original_filename(client):
    r = _upload(client, b"payload", "My Report.txt")
    assert r.status_code == 200
    body = r.get_json()
    assert body["original_filename"] == "My Report.txt"
    # secure_filename collapses spaces to underscores.
    assert body["filename"] == "My_Report.txt"


def test_upload_image_flagged_as_image(client):
    r = _upload(client, b"\x89PNG\r\n\x1a\n", "pixel.png")
    body = r.get_json()
    assert body["is_image"] is True
    assert body["mime"] == "image/png"


def test_upload_unknown_type_gets_octet_stream(client):
    r = _upload(client, b"bits", "mystery.unknownext")
    body = r.get_json()
    assert body["is_image"] is False
    assert body["mime"] == "application/octet-stream"


def test_record_has_absolute_url_and_timestamp(client):
    r = _upload(client, b"hi", "u.txt")
    body = r.get_json()
    assert body["url"].startswith("http")
    assert body["url"].endswith("/files/u.txt")
    # ISO-8601 timestamp with timezone offset.
    assert "T" in body["uploaded_at"]
    assert body["uploaded_at"].endswith("+00:00")


# --- download / delete edge cases -------------------------------------------

def test_download_missing_file_404(client):
    r = client.get("/files/does-not-exist.txt")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_delete_missing_file_404(client):
    r = client.delete("/files/ghost.txt")
    assert r.status_code == 404


def test_delete_removes_from_listing(client):
    _upload(client, b"a", "gone.txt")
    assert client.get("/api/files").get_json()["count"] == 1
    r = client.delete("/files/gone.txt")
    assert r.status_code == 200
    assert r.get_json()["deleted"] == "gone.txt"
    assert client.get("/api/files").get_json()["count"] == 0


def test_download_path_traversal_blocked(client):
    # secure_filename strips directory components, so this cannot escape.
    r = client.get("/files/..%2f..%2fapp.py")
    assert r.status_code == 404


# --- filename generation ----------------------------------------------------

def test_generate_safe_filename_defaults_to_upload(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "UPLOAD_FOLDER", str(tmp_path))
    # A name made entirely of unsafe characters reduces to empty -> "upload".
    assert app_module.generate_safe_filename("../../") == "upload"


def test_generate_safe_filename_truncates_long_names(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "UPLOAD_FOLDER", str(tmp_path))
    long_name = ("a" * 200) + ".txt"
    result = app_module.generate_safe_filename(long_name)
    assert result.endswith(".txt")
    assert len(result) < len(long_name)


def test_generate_safe_filename_increments_on_collision(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "UPLOAD_FOLDER", str(tmp_path))
    (tmp_path / "a.txt").write_text("x")
    (tmp_path / "a_1.txt").write_text("x")
    assert app_module.generate_safe_filename("a.txt") == "a_2.txt"


# --- human_size helper ------------------------------------------------------

@pytest.mark.parametrize(
    "num_bytes,expected",
    [
        (0, "0 B"),
        (1023, "1023 B"),
        (1024, "1.0 KB"),
        (1024 ** 3, "1.0 GB"),
        (1024 ** 4, "1.0 TB"),
        (1024 ** 5, "1.0 PB"),
    ],
)
def test_human_size_units(num_bytes, expected):
    assert app_module.human_size(num_bytes) == expected


# --- request-size limit -----------------------------------------------------

def test_oversized_upload_returns_413(client, monkeypatch):
    monkeypatch.setitem(app_module.app.config, "MAX_CONTENT_LENGTH", 10)
    r = client.post(
        "/upload",
        data={"file": (io.BytesIO(b"x" * 1000), "big.bin")},
        content_type="multipart/form-data",
    )
    assert r.status_code == 413
    assert "Maximum size" in r.get_json()["error"]
