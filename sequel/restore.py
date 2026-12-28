"""Recover the original ZIPs without changing the stored snapshot. Python 3.9+."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parent


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify(path, info):
    if path.stat().st_size != info["size"] or digest(path) != info["sha256"]:
        raise ValueError(f"Size or SHA-256 mismatch for {path}")
    with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        if bad:
            raise ValueError(f"CRC mismatch in {path} at {bad}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="also recover earlier studies")
    parser.add_argument("--verify", action="store_true", help="check snapshot files only")
    parser.add_argument("--out", type=Path, default=ROOT / "restored")
    args = parser.parse_args()
    if args.verify:
        rows = (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        for row in rows:
            expected, name = row.split("  ", 1)
            if digest(ROOT / name) != expected:
                raise ValueError(f"SHA-256 mismatch for {name}")
        print(f"Verified {len(rows)} files against SHA256SUMS")
        return
    catalog = json.loads((ROOT / "archives.json").read_text(encoding="utf-8"))
    for name, info in catalog.items():
        if not args.all and name.startswith("archive/"):
            continue
        output = args.out / Path(name).name
        output.parent.mkdir(parents=True, exist_ok=True)
        if not output.exists():
            with tempfile.TemporaryDirectory(dir=output.parent) as work:
                tmp = Path(work) / output.name
                with tmp.open("xb") as dest:
                    for part in info["parts"] or [name]:
                        with (ROOT / part).open("rb") as src:
                            shutil.copyfileobj(src, dest)
                verify(tmp, info)
                if output.exists():
                    raise FileExistsError(output)
                tmp.rename(output)
        else:
            verify(output, info)
        print("OK", info["sha256"][:12], output.name)


if __name__ == "__main__":
    main()
