"""Verify packaged inputs or run the frozen matched and withheld-period analyses."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys

BASE = Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--run", action="store_true")
    args = parser.parse_args()
    records = (BASE / "MANIFEST.sha256").read_text(encoding="utf8").splitlines()
    for line in records:
        digest, name = line.split("  ", 1)
        if hashlib.sha256((BASE / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Checksum mismatch: " + name)
    print(f"Verified {len(records)} files")
    if args.run:
        sys.path.insert(0, str(BASE / "study"))
        import contracts
        import holdout
        out = BASE / "recomputed"
        out.mkdir(exist_ok=True)
        contracts.run(BASE, out)
        subprocess.run([sys.executable, str(BASE / "study/matched.py"), "--root", str(BASE), "--out", str(out)], check=True)
        holdout.run(BASE, out)
        print(f"Results written to {out}")

if __name__ == "__main__":
    main()
