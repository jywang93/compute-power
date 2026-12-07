"""Verify the public package's SHA-256 manifest without research computation."""
from pathlib import Path
import hashlib

root = Path(__file__).resolve().parent
records = (root / 'MANIFEST.sha256').read_text(encoding='utf8').splitlines()
for line in records:
    expected, relative = line.split('  ', 1)
    path = root / relative
    if not path.is_file():
        raise SystemExit('Missing file: ' + relative)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit('Hash mismatch: ' + relative)
print(f'Verified {len(records)} files; no research calculation was run.')
