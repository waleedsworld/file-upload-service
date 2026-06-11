import os
import hashlib
import mimetypes
from datetime import datetime, timezone

from flask import Flask, request, jsonify, send_from_directory, render_template
from werkzeug.utils import secure_filename

app = Flask(__name__)

UPLOAD_FOLDER = 'uploads'
MAX_FILENAME_LENGTH = 100
MAX_CONTENT_LENGTH = 100 * 1024 * 1024  # 100 MB

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def human_size(num_bytes):
    """Turn a raw byte count into something a human actually wants to read."""
    step = 1024.0
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if num_bytes < step:
            if unit == 'B':
                return f"{int(num_bytes)} {unit}"
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= step
    return f"{num_bytes:.1f} PB"


def generate_safe_filename(original_filename):
    safe_name = secure_filename(original_filename)
    if not safe_name:
        safe_name = 'upload'

    name_parts = safe_name.rsplit('.', 1)
    if len(name_parts) == 2:
        name, ext = name_parts
    else:
        name = safe_name
        ext = ''

    if len(safe_name) > MAX_FILENAME_LENGTH:
        name_hash = hashlib.md5(original_filename.encode()).hexdigest()[:8]
        name = f"{name[:20]}_{name_hash}"
        safe_name = f"{name}.{ext}" if ext else name

    counter = 1
    final_name = safe_name
    while os.path.exists(os.path.join(UPLOAD_FOLDER, final_name)):
        if ext:
            final_name = f"{name}_{counter}.{ext}"
        else:
            final_name = f"{name}_{counter}"
        counter += 1

    return final_name


def file_checksum(filepath):
    """Compute the SHA-256 hex digest of a stored file, streaming to keep
    memory flat even for large (100MB) uploads."""
    digest = hashlib.sha256()
    with open(filepath, 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def file_record(filename, with_checksum=False):
    """Build the metadata dict for a single stored file.

    Hashing is opt-in (with_checksum): the list view stays cheap, while the
    single-file view and upload response expose a SHA-256 digest so callers
    can verify integrity of what actually landed on disk.
    """
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    stat = os.stat(filepath)
    mime, _ = mimetypes.guess_type(filename)
    base_url = request.host_url.rstrip('/')
    record = {
        'filename': filename,
        'url': f"{base_url}/files/{filename}",
        'size': stat.st_size,
        'size_human': human_size(stat.st_size),
        'mime': mime or 'application/octet-stream',
        'is_image': bool(mime and mime.startswith('image/')),
        'uploaded_at': datetime.fromtimestamp(
            stat.st_mtime, tz=timezone.utc
        ).isoformat(),
    }
    if with_checksum:
        record['sha256'] = file_checksum(filepath)
    return record


def list_files():
    entries = []
    for filename in os.listdir(UPLOAD_FOLDER):
        full = os.path.join(UPLOAD_FOLDER, filename)
        if os.path.isfile(full):
            entries.append(file_record(filename))
    entries.sort(key=lambda e: e['uploaded_at'], reverse=True)
    return entries


@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']

    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    try:
        filename = generate_safe_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        record = file_record(filename, with_checksum=True)
        record.update({'success': True, 'original_filename': file.filename})
        return jsonify(record), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/files', methods=['GET'])
def api_files():
    files = list_files()
    return jsonify({'files': files, 'count': len(files)}), 200


@app.route('/api/files/<path:filename>', methods=['GET'])
def api_file_detail(filename):
    """Full metadata for one file, including its SHA-256 checksum for
    integrity verification."""
    safe = secure_filename(filename)
    if not safe or not os.path.isfile(os.path.join(app.config['UPLOAD_FOLDER'], safe)):
        return jsonify({'error': 'File not found'}), 404
    return jsonify(file_record(safe, with_checksum=True)), 200


@app.route('/api/stats', methods=['GET'])
def api_stats():
    """Aggregate stats for the whole vault: file count, total bytes and a
    breakdown by top-level MIME category (image, text, application, ...)."""
    files = list_files()
    total_bytes = sum(f['size'] for f in files)
    by_type = {}
    for f in files:
        category = f['mime'].split('/')[0]
        bucket = by_type.setdefault(category, {'count': 0, 'bytes': 0})
        bucket['count'] += 1
        bucket['bytes'] += f['size']
    return jsonify({
        'count': len(files),
        'total_bytes': total_bytes,
        'total_human': human_size(total_bytes),
        'by_type': by_type,
    }), 200


@app.route('/files/<path:filename>', methods=['GET'])
def serve_file(filename):
    safe = secure_filename(filename)
    if not safe or not os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], safe)):
        return jsonify({'error': 'File not found'}), 404
    return send_from_directory(app.config['UPLOAD_FOLDER'], safe)


@app.route('/files/<path:filename>', methods=['DELETE'])
def delete_file(filename):
    safe = secure_filename(filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], safe)
    if not safe or not os.path.exists(filepath):
        return jsonify({'error': 'File not found'}), 404
    os.remove(filepath)
    return jsonify({'success': True, 'deleted': safe}), 200


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy', 'service': 'file-upload-service'}), 200


@app.route('/api', methods=['GET'])
def api_index():
    return jsonify({
        'service': 'File Upload Service',
        'endpoints': {
            'upload': {
                'method': 'POST',
                'path': '/upload',
                'description': 'Upload a file (multipart/form-data with file field)',
                'max_size': '100MB',
            },
            'list': {
                'method': 'GET',
                'path': '/api/files',
                'description': 'List every uploaded file with metadata',
            },
            'detail': {
                'method': 'GET',
                'path': '/api/files/<filename>',
                'description': 'Metadata for one file, including its SHA-256 checksum',
            },
            'stats': {
                'method': 'GET',
                'path': '/api/stats',
                'description': 'Aggregate vault stats: count, total size, breakdown by type',
            },
            'download': {
                'method': 'GET',
                'path': '/files/<filename>',
                'description': 'Download / view an uploaded file',
            },
            'delete': {
                'method': 'DELETE',
                'path': '/files/<filename>',
                'description': 'Delete an uploaded file',
            },
        },
    }), 200


@app.route('/', methods=['GET'])
def index():
    return render_template('index.html', max_size=MAX_CONTENT_LENGTH // (1024 * 1024))


@app.errorhandler(413)
def too_large(e):
    limit = MAX_CONTENT_LENGTH // (1024 * 1024)
    return jsonify({'error': f'File too large. Maximum size is {limit}MB.'}), 413


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
