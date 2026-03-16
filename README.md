# File Upload Service

Flask API that accepts any file type and returns live URLs. Automatically handles long filenames and duplicates.

## Endpoints

### Upload File
```bash
curl -F "file=@yourfile.pdf" http://localhost:5000/upload
```

### Download File
```
GET http://localhost:5000/files/<filename>
```

## Features
- Accepts any file extension
- Max file size: 100MB
- Long filenames (>100 chars) are automatically shortened with hash
- Duplicate filenames get numbered suffix (file_1.txt, file_2.txt)
- Secure filename sanitization
