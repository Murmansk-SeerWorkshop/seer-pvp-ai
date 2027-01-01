"""Prepare the checked-in offline engine. Only the game database is external."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import tarfile

BASE = Path(__file__).resolve().parent
PREFIX = "DeepSee-R-Training-17235/engine/"
DATABASE = "scripts/data/processed/seer_unity.sqlite"
DB_HASH = "cc3d2cf48661290d38ca42eab1b36bbd53db10141f757cb29612c6560e2ff9b5"
PACKAGE_HASH = "ad1e7856a246ca7b5dd41ba71866a5929855d7b00257ca0d888b19823f205cfb"
# The same lock digest is checked against staged Git objects by tools/check_public.py.
LOCK_HASH = "34bb7eec7c92e2d04c678375cd8d72857cd94359dcbdc67043b445d0a4a8e941"
ADDITIONS = {
    "include/astra_shenliu_data.h", "include/astra_shenliu.h",
    "resources/moves_lib/astra_shenliu.cpp", "resources/soul_lib/astra_shenliu.cpp",
    "include/astra_gear.h", "include/astra_outfit_effects.h", "include/astra_priority.h",
    "resources/moves_lib/astra_catalog.cpp", "resources/soul_lib/astra_catalog.cpp",
    "resources/suit_lib/astra_outfits.cpp",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def upstream() -> dict[str, str]:
    """SHA-256 of the LF-normalized originals before any local changes."""
    data = (BASE / "upstream.sha256").read_bytes().replace(b"\r\n", b"\n")
    if sha(data) != LOCK_HASH:
        raise ValueError("unexpected upstream manifest")
    return {name: digest for digest, name in
            (line.split("  ", 1) for line in data.decode("ascii").splitlines())}


def read_source(root: Path, name: str) -> bytes:
    path = root / name
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(f"link in engine sources: {name}")
    return path.read_bytes().replace(b"\r\n", b"\n")


def verify_checkout(engine: Path, original: dict[str, str]) -> None:
    """Optional audit of the old --engine input. Never build from that checkout."""
    root = engine.resolve(strict=True)
    for name, digest in original.items():
        if sha(read_source(root, name)) != digest:
            raise ValueError(f"unexpected upstream source: {name}")


def sources(engine: Path, original: dict[str, str]) -> dict[str, bytes]:
    if engine.is_symlink():
        raise ValueError("linked source directory")
    root = engine.resolve(strict=True)
    expected = original.keys() | ADDITIONS
    actual = set()
    for path in root.rglob("*"):
        if path.is_symlink() or path.resolve() != path:
            raise ValueError(f"unexpected link: {path}")
        if not path.is_dir():
            actual.add(path.relative_to(root).as_posix())
    if actual != expected:
        raise ValueError(f"missing: {sorted(expected - actual)}, unexpected: {sorted(actual - expected)}")
    result = {}
    for name in sorted(expected):
        data = read_source(root, name)
        notice = b"// AstraSeer " if name in ADDITIONS else b"// Modified by AstraSeer "
        if sha(data) != original.get(name) and not data.startswith(notice):
            raise ValueError(f"missing AstraSeer modification notice: {name}")
        result[name] = data
    return result


def unpack(stream) -> bytes:
    """Read just the pinned database, never external sources or executable files."""
    data = None
    with tarfile.open(fileobj=stream, mode="r|gz") as archive:
        for entry in archive:
            if entry.name != PREFIX + DATABASE:
                continue
            if data is not None or not entry.isfile() or not 0 < entry.size <= 8585216:
                raise ValueError("unexpected database member")
            with archive.extractfile(entry) as member:
                data = member.read()
    if data is None:
        raise ValueError("missing database member")
    return data


def database(*, path: Path | None = None, archive: Path | None = None) -> bytes:
    if archive is not None:
        with archive.open("rb") as raw:
            digest = hashlib.sha256()
            for block in iter(lambda: raw.read(1024 * 1024), b""):
                digest.update(block)
            if digest.hexdigest() != PACKAGE_HASH:
                raise ValueError("unexpected archive SHA-256")
            raw.seek(0)
            data = unpack(raw)
    elif path is not None:
        with path.open("rb") as raw:
            data = raw.read(8585216 + 1)
    else:
        raise ValueError("missing database")
    if sha(data) != DB_HASH:
        raise ValueError("unexpected database, use the 17235 package")
    return data


def stage(dest: Path, files: dict[str, bytes]) -> None:
    # A stale C++ file or header can change plugin registration and include resolution.
    marker = dest / ".astra-sbs"
    if dest.is_symlink() or dest.resolve() != dest.absolute():
        raise ValueError("use a dedicated build directory without links")
    if dest.exists():
        if any(dest.iterdir()) and (not marker.is_file() or marker.is_symlink()
                                   or marker.read_bytes() != b"generated\n"):
            raise ValueError("choose a fresh output directory")
        for path in dest.rglob("*"):
            if path.is_symlink() or path.resolve() != path.absolute():
                raise ValueError("link in generated sources")
            if path != marker and not path.is_dir() and path.relative_to(dest).as_posix() not in files:
                raise ValueError(f"unexpected build input {path.name}, use a fresh directory")
    else:
        dest.mkdir(parents=True)
    if not marker.exists():
        marker.write_bytes(b"generated\n")
    for name, data in files.items():
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_bytes() != data:
            # Replace our generated copy without modifying another hard link.
            from tempfile import NamedTemporaryFile
            with NamedTemporaryFile(dir=target.parent, delete=False) as out:
                out.write(data)
            Path(out.name).replace(target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--archive", type=Path)
    group.add_argument("--database", type=Path)
    group.add_argument("--sources-only", action="store_true")
    parser.add_argument("--engine", type=Path, help="also verify an original upstream checkout")
    parser.add_argument("--revision", type=Path, help="emit deterministic offline replay identity")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.engine and not args.database:
        parser.error("--engine requires --database")
    original = upstream()
    if args.engine:
        verify_checkout(args.engine, original)
    files = sources(BASE / "engine", original)
    print(f"Verified {len(files)} checked-in C++ files")
    if not args.sources_only:
        files[DATABASE] = database(path=args.database, archive=args.archive)
    stage(args.output, files)
    if args.revision:
        # Keep match identity independent of local paths, timestamps and compiler.
        sources_for_replay = dict(files)
        for name in ("session.hpp", "roster.hpp", "runtime.hpp", "text.hpp", "referee.cpp", "catalog.py"):
            sources_for_replay[name] = (BASE / name).read_bytes().replace(b"\r\n", b"\n")
        rows = "".join(f"{sha(value)}  {name}\n" for name, value in sorted(sources_for_replay.items()))
        header = f'#pragma once\n#define ASTRA_REVISION "{sha(rows.encode())}"\n'.encode("ascii")
        if not args.revision.exists() or args.revision.read_bytes() != header:
            args.revision.write_bytes(header)


if __name__ == "__main__":
    main()
