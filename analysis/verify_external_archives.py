"""Check retained historical ZIP files without extracting them."""
import csv, hashlib, pathlib, sys
base = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path.cwd()
manifest = pathlib.Path(__file__).resolve().parents[1]/'provenance'/'external_archives.csv'
failed = 0
with manifest.open(newline='', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        path = base / row['filename']
        if not path.is_file():
            print('MISSING', path.name); failed += 1; continue
        with path.open('rb') as fp:
            digest = hashlib.file_digest(fp, 'sha256').hexdigest()
        ok = digest == row['sha256'] and path.stat().st_size == int(row['bytes'])
        print('PASS' if ok else 'FAIL', path.name)
        failed += not ok
sys.exit(bool(failed))
