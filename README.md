# DR0P — File Upload Service

> Drop a file, get a shareable link. Instantly. No database, no cloud SDK, no sign-up.

[![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Flask](https://img.shields.io/badge/Flask-3.0-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)](tests/test_app.py)
[![Max upload](https://img.shields.io/badge/max%20upload-100%20MB-4c9a2a)](#configuration)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](#license)
[![No build step](https://img.shields.io/badge/frontend-vanilla%20JS-f7df1e?logo=javascript&logoColor=black)](templates/index.html)

DR0P is a tiny, no-nonsense Flask service that takes **any** file you throw at it and hands back a clean, shareable URL. It ships with a drag-and-drop web console (the *vault*), a JSON API for scripts and CI, automatic filename sanitizing, duplicate-name handling, and human-readable file sizes — all in a single readable `app.py`.

It's the file host equivalent of "here, hold this."

![DR0P upload console](docs/media/hero.png)

---

## Demo

![DR0P drag-and-drop demo](assets/demo.png)

The console mid-session: the dropzone up top, a populated vault below with an image thumbnail and typed file cards. See [`assets/`](assets/) for the active-drag and mobile captures.

---

## Why you might want this

- **You need a quick file link.** A screenshot, a build artifact, a PDF — upload it, copy the link, paste it into Slack. Done.
- **You want it in a script.** One `curl` line uploads and returns JSON with the URL. Great for CI, cron jobs, or "email me the report" bots.
- **You want to own it.** It's a couple hundred lines of readable Python. Self-host it anywhere Python runs.

## Features

- **Drag-and-drop console** — a keyboard-and-mouse-friendly web UI with live upload progress, image thumbnails, copy-link buttons, and one-click delete.
- **Accepts any file type** — images, PDFs, zips, CSVs, whatever. Up to **100 MB** per file (configurable).
- **Smart filenames** — filenames are sanitized (`secure_filename`), names longer than 100 chars get shortened with a stable hash, and duplicates are auto-numbered (`report.csv`, `report_1.csv`, `report_2.csv`).
- **Clean JSON API** — `upload`, `list`, `detail`, `stats`, `download`, and `delete` endpoints. Everything a script needs.
- **Integrity checksums** — every upload and single-file lookup returns a streaming **SHA-256** digest so you can verify exactly what landed on disk.
- **Vault stats** — `GET /api/stats` gives a live count, total size, and a breakdown by file type.
- **Human-readable metadata** — every file reports its size as `20.9 KB`, MIME type, image flag, and upload timestamp.
- **Path-traversal safe** — every filename on the way in and out passes through Werkzeug's `secure_filename`.
- **Zero dependencies beyond Flask** — no database, no external services; uploads land in a plain `uploads/` folder.

![Mobile view](docs/media/mobile.png)

---

## Quick start

You'll need **Python 3.9 or newer**. Check what you've got:

```bash
python3 --version
```

If that prints something like `Python 3.11.x`, you're good. If not, grab Python from [python.org](https://www.python.org/downloads/).

Now, step by step — copy and paste each block:

**1. Get the code and enter the folder**

```bash
git clone https://github.com/waleedsworld/file-upload-service.git
cd file-upload-service
```

**2. Create a virtual environment** (a sandbox so this project's packages don't touch the rest of your system)

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

You'll know it worked when your prompt gets a little `(venv)` badge.

**3. Install the dependencies**

```bash
pip install -r requirements.txt
```

**4. Run it**

```bash
python app.py
```

Flask boots up. Open **http://localhost:5000** in your browser and you'll land on the DR0P console. Drag a file in. That's the whole thing.

> Want a different port? `PORT=8080 python app.py`

---

## Using the API

The web UI is just a friendly face over a plain HTTP API. Here it is directly.

### Upload a file

```bash
curl -F "file=@yourfile.pdf" http://localhost:5000/upload
```

```json
{
  "success": true,
  "filename": "yourfile.pdf",
  "original_filename": "yourfile.pdf",
  "url": "http://localhost:5000/files/yourfile.pdf",
  "size": 1024,
  "size_human": "1.0 KB",
  "mime": "application/pdf",
  "is_image": false,
  "uploaded_at": "2026-03-16T09:12:00+00:00"
}
```

### List everything you've uploaded

```bash
curl http://localhost:5000/api/files
```

Returns `{ "files": [ ... ], "count": N }`, newest first.

### Inspect one file (with checksum)

```bash
curl http://localhost:5000/api/files/yourfile.pdf
```

Returns the full metadata for a single file plus a `sha256` digest so you
can verify the bytes that actually landed on disk. The same `sha256` is
returned in the response of every `POST /upload`.

### Vault stats

```bash
curl http://localhost:5000/api/stats
```

Returns `{ "count": N, "total_bytes": ..., "total_human": "...", "by_type": { ... } }`
— a quick aggregate of everything stored, broken down by MIME category.

### Download / view a file

```
GET /files/<filename>
```

### Delete a file

```bash
curl -X DELETE http://localhost:5000/files/yourfile.pdf
```

### Health check

```bash
curl http://localhost:5000/health
# {"status": "healthy", "service": "file-upload-service"}
```

The full machine-readable endpoint list lives at `GET /api`.

---

## Endpoint cheat-sheet

| Method   | Path                | What it does                              |
| -------- | ------------------- | ----------------------------------------- |
| `GET`    | `/`                 | The drag-and-drop web console             |
| `POST`   | `/upload`           | Upload a file (multipart, field `file`)   |
| `GET`    | `/api/files`        | List all files with metadata              |
| `GET`    | `/api/files/<name>` | One file's metadata + SHA-256 checksum    |
| `GET`    | `/api/stats`        | Aggregate vault stats by type             |
| `GET`    | `/files/<filename>` | Download / view a file                    |
| `DELETE` | `/files/<filename>` | Delete a file                             |
| `GET`    | `/health`           | Liveness probe                            |
| `GET`    | `/api`              | JSON API reference                        |

---

## Running the tests

The service ships with a pytest suite covering uploads, listing, duplicate handling, download, delete, and the size formatter.

```bash
pip install pytest
python -m pytest tests/ -q
```

```
......                                                                   [100%]
6 passed
```

---

## Configuration

A couple of knobs near the top of `app.py`:

| Setting               | Default    | Meaning                                       |
| --------------------- | ---------- | --------------------------------------------- |
| `MAX_CONTENT_LENGTH`  | 100 MB     | Reject uploads larger than this               |
| `MAX_FILENAME_LENGTH` | 100        | Names longer than this get hashed + shortened |
| `UPLOAD_FOLDER`       | `uploads/` | Where files land on disk                      |
| `PORT` (env)          | 5000       | Port the server binds to                      |

---

## Architecture

DR0P is deliberately small — one Flask app, one template, one storage directory.

```
Browser / curl / CI
        │
        ▼
┌───────────────────────────┐
│          app.py           │
│  ┌─────────────────────┐  │
│  │ Flask routes        │  │   /  /upload  /api/files
│  │                     │  │   /files/<name>  /health  /api
│  └─────────┬───────────┘  │
│            │              │
│  secure_filename() ───────┼──▶ path-traversal-safe names
│  generate_safe_filename() │    dedupe + hash-shorten
│  file_record()  ──────────┼──▶ size / mime / timestamp metadata
│            │              │
└────────────┼──────────────┘
             ▼
        uploads/  (plain files on disk)
```

- **Flask** handles routing and multipart parsing.
- **Werkzeug's `secure_filename`** produces path-traversal-safe names on every read and write.
- **A single `uploads/` directory** is the whole storage layer — swap in S3/GCS later if you outgrow local disk.
- **A dependency-free frontend** — one HTML template (`templates/index.html`), vanilla JS, no build step.

The whole app is one file (`app.py`) plus one template. Read it top to bottom in five minutes.

---

## Project layout

```
file-upload-service/
├── app.py                 # the entire service
├── requirements.txt       # Flask + Werkzeug
├── requirements-dev.txt   # pytest + tooling
├── pytest.ini             # test configuration
├── templates/
│   └── index.html         # drag-and-drop console (vanilla JS)
├── tests/
│   ├── test_app.py        # core endpoint suite
│   └── test_api.py        # extended API suite
├── docs/media/            # README screenshots
└── assets/                # demo captures of the console
    ├── demo.png
    ├── dropzone-active.png
    └── mobile.png
```

---

## Live demo

Live demo — deploying soon.

---

## License

MIT — do what you like with it.

Built by **Waleed Ajmal**.
