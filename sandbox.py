"""Local owner controls for the optional WASI runner. No MCP tool can approve code."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNTIME_URL = ("https://github.com/brettcannon/cpython-wasi-build/releases/download/"
               "v3.14.11/python-3.14.11-wasi_sdk-24.zip")
RUNTIME_SHA256 = "b14b2a33a64ab8b48cc21ab0fcc87d6164de8b60edb174d75a031ccea5112a81"
RUNTIME_MAX = 16_000_000
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}")
MAX_FILES, MAX_BYTES = 128, 4_000_000


def checked_name(value: str) -> str:
    if not NAME.fullmatch(value) or re.fullmatch(
        r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", value, re.IGNORECASE
    ):
        raise ValueError("Use a simple name with letters, digits, hyphens or underscores.")
    return value


def _check_path(path: Path, directory: bool) -> None:
    info = path.lstat()
    linked = (stat.S_ISLNK(info.st_mode) or
              getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    valid = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if linked or not valid or (not directory and info.st_nlink != 1):
        raise ValueError("Runner inputs must be direct, unlinked directories and regular files.")


def snapshot(root: Path, project: str) -> tuple[str, dict[str, bytes]]:
    """Read bounded sources once. The digest and the worker use the very same bytes."""
    project = checked_name(project)
    shared = root / "shared_files"
    _check_path(shared, True)
    base = shared / project
    files: dict[str, bytes] = {}
    count = size = 0

    def visit(folder: Path, depth: int) -> None:
        nonlocal count, size
        if depth > 8:
            raise ValueError("Runner project is too deep.")
        _check_path(folder, True)
        for child in folder.iterdir():
            count += 1
            if count > 512:
                raise ValueError("Too many entries in runner project.")
            if child.name.startswith(".") or child.name in {"__pycache__", "node_modules"}:
                continue
            if child.is_dir():
                checked_name(child.name)
                visit(child, depth + 1)
            elif child.suffix == ".py":
                checked_name(child.stem)
                _check_path(child, False)
                with child.open("rb") as src:
                    content = src.read(500_001)
                size += len(content)
                if len(content) > 500_000 or size > MAX_BYTES or len(files) >= MAX_FILES:
                    raise ValueError("Limit of 128 files, 500,000 bytes each and 4 MB total.")
                content.decode("utf-8")
                files[child.relative_to(base).as_posix()] = content

    visit(base, 0)
    if not files:
        raise ValueError("No Python source files found.")
    manifest = [(p, hashlib.sha256(files[p]).hexdigest()) for p in sorted(files)]
    digest = hashlib.sha256(json.dumps([project, manifest], separators=(",", ":")).encode())
    return digest.hexdigest(), files


def atomic_save(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        tmp.write(content)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def verify_runtime(archive: bytes) -> bytes:
    if hashlib.sha256(archive).hexdigest() != RUNTIME_SHA256:
        raise ValueError("WASI runtime integrity check failed. Run sandbox.py install locally.")
    return archive


def install_runtime(root: Path, local: Path | None = None) -> None:
    # This is an explicit host-side setup step. Requests never download dependencies.
    source = local.open("rb") if local else urllib.request.urlopen(RUNTIME_URL, timeout=120)
    with source:
        raw = verify_runtime(source.read(RUNTIME_MAX + 1))
    atomic_save(root / "data" / "python-wasi.zip", raw)


def approve(root: Path, project: str, digest: str) -> None:
    current, _ = snapshot(root, project)
    if current != digest:
        raise ValueError("Snapshot changed. Inspect and review it again.")
    record = {"project": project, "sha256": current}
    atomic_save(root / "data" / "runner.json", json.dumps(record).encode())


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    ops = cli.add_subparsers(dest="action", required=True)
    ops.add_parser("install").add_argument("--archive", type=Path, help="Verified offline download")
    ops.add_parser("inspect").add_argument("project")
    pin = ops.add_parser("approve")
    pin.add_argument("project")
    pin.add_argument("sha256")
    ops.add_parser("revoke")
    args = cli.parse_args()
    if args.action == "install":
        install_runtime(ROOT, args.archive)
        print("Verified and saved the WASI runtime.")
    elif args.action == "inspect":
        digest, files = snapshot(ROOT, args.project)
        for path in sorted(files):
            print(hashlib.sha256(files[path]).hexdigest(), path)
        print("Review the listed files locally before approving this snapshot.")
        print("Snapshot SHA-256", digest)
    elif args.action == "approve":
        approve(ROOT, args.project, args.sha256)
        print("Approved this exact snapshot. Future changes require review.")
    else:
        (ROOT / "data" / "runner.json").unlink(missing_ok=True)
        print("Future runs disabled. Stop any active app separately.")


if __name__ == "__main__":
    main()
