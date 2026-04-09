#!/usr/bin/env python3
"""Sort photos and videos into year/month folders and remove duplicates.

Features:
- Detect capture date from image EXIF metadata when available.
- Detect date from timestamp patterns in file names.
- Fall back to file modification time when date is not found.
- Organize media into <destination>/<YYYY>/<MM>/.
- Detect duplicates by SHA-256 hash.
- Delete duplicates (default) or keep them with a flag.
- Dry-run mode to preview all operations.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, Optional, Sequence, Tuple

try:
    from PIL import ExifTags, Image
except ImportError:  # Optional dependency for EXIF support.
    Image = None
    ExifTags = None


IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".webp",
    ".tif",
    ".tiff",
    ".bmp",
}

VIDEO_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".wmv",
    ".m4v",
    ".3gp",
    ".webm",
}

SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS

# Common filename patterns like:
# 20240318_142200, IMG_20240318_142200, 2024-03-18 14.22.00, 2024-03-18
FILENAME_PATTERNS: Sequence[Tuple[re.Pattern[str], str]] = (
    (re.compile(r"(20\d{2})(\d{2})(\d{2})[_-]?(\d{2})(\d{2})(\d{2})"), "%Y%m%d%H%M%S"),
    (re.compile(r"(20\d{2})[-_](\d{2})[-_](\d{2})[ T._-]?(\d{2})[.:_-]?(\d{2})[.:_-]?(\d{2})"), "%Y%m%d%H%M%S"),
    (re.compile(r"(20\d{2})(\d{2})(\d{2})"), "%Y%m%d"),
    (re.compile(r"(20\d{2})[-_](\d{2})[-_](\d{2})"), "%Y%m%d"),
)


@dataclass
class Stats:
    scanned: int = 0
    organized: int = 0
    duplicates_deleted: int = 0
    duplicates_kept: int = 0
    skipped: int = 0


def iter_media_files(root: Path, excluded_root: Optional[Path] = None) -> Iterable[Path]:
    """Yield supported media files recursively."""
    for path in root.rglob("*"):
        if not path.is_file():
            continue

        if excluded_root is not None:
            try:
                path.relative_to(excluded_root)
                continue
            except ValueError:
                pass

        if path.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield path


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute file SHA-256 in chunks to avoid high memory usage."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def datetime_from_exif(path: Path) -> Optional[datetime]:
    """Read DateTimeOriginal or DateTime from image EXIF metadata."""
    if Image is None or ExifTags is None:
        return None

    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        return None

    try:
        with Image.open(path) as img:
            exif = img.getexif()
            if not exif:
                return None

            tag_map = {ExifTags.TAGS.get(tag_id, str(tag_id)): value for tag_id, value in exif.items()}
            for key in ("DateTimeOriginal", "DateTimeDigitized", "DateTime"):
                value = tag_map.get(key)
                if value:
                    # EXIF format: YYYY:MM:DD HH:MM:SS
                    return datetime.strptime(str(value), "%Y:%m:%d %H:%M:%S")
    except Exception:
        return None

    return None


def datetime_from_filename(path: Path) -> Optional[datetime]:
    """Extract datetime from common timestamp patterns in file names."""
    name = path.stem
    for pattern, fmt in FILENAME_PATTERNS:
        match = pattern.search(name)
        if not match:
            continue

        value = "".join(match.groups())
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue

    return None


def determine_datetime(path: Path) -> datetime:
    """Find best date source: EXIF -> filename -> file modification time."""
    for resolver in (datetime_from_exif, datetime_from_filename):
        dt = resolver(path)
        if dt is not None:
            return dt

    return datetime.fromtimestamp(path.stat().st_mtime)


def unique_destination_path(destination: Path) -> Path:
    """Create a non-conflicting path by appending an index when needed."""
    if not destination.exists():
        return destination

    stem = destination.stem
    suffix = destination.suffix
    parent = destination.parent

    index = 1
    while True:
        candidate = parent / f"{stem}_{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def move_or_report(src: Path, dst: Path, dry_run: bool) -> None:
    if dry_run:
        print(f"[DRY-RUN] MOVE: {src} -> {dst}")
        return

    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))


def delete_or_report(path: Path, dry_run: bool) -> None:
    if dry_run:
        print(f"[DRY-RUN] DELETE DUPLICATE: {path}")
        return

    path.unlink(missing_ok=True)


def sort_media(
    source_dir: Path,
    destination_dir: Path,
    delete_duplicates: bool,
    dry_run: bool,
    duplicates_dir: Optional[Path] = None,
    progress_callback: Optional[Callable[[int, int, Path, str], None]] = None,
) -> Stats:
    stats = Stats()

    source_dir = source_dir.resolve()
    destination_dir = destination_dir.resolve()
    duplicates_dir = duplicates_dir.resolve() if duplicates_dir is not None else None

    excluded_root: Optional[Path] = None
    try:
        destination_dir.relative_to(source_dir)
        excluded_root = destination_dir
    except ValueError:
        pass

    hash_index: Dict[str, Path] = {}

    files = sorted(iter_media_files(source_dir, excluded_root=excluded_root))
    total_files = len(files)

    for index, src in enumerate(files, start=1):
        if progress_callback is not None:
            progress_callback(index, total_files, src, "scanning")

        stats.scanned += 1

        try:
            file_hash = sha256_file(src)
        except Exception as exc:
            print(f"SKIP (hash error): {src} ({exc})")
            stats.skipped += 1
            continue

        existing = hash_index.get(file_hash)
        if existing is not None and existing.exists():
            if delete_duplicates:
                if progress_callback is not None:
                    progress_callback(index, total_files, src, "deleting duplicate")
                delete_or_report(src, dry_run)
                stats.duplicates_deleted += 1
            else:
                if duplicates_dir is not None:
                    duplicate_dst = unique_destination_path(duplicates_dir / src.name)
                    if progress_callback is not None:
                        progress_callback(index, total_files, src, "moving duplicate")
                    move_or_report(src, duplicate_dst, dry_run)
                else:
                    print(f"KEEP DUPLICATE: {src} (same as {existing})")
                stats.duplicates_kept += 1
            continue

        capture_dt = determine_datetime(src)
        target_dir = destination_dir / f"{capture_dt.year:04d}" / f"{capture_dt.month:02d}"
        desired_dst = target_dir / src.name

        if src.resolve() == desired_dst.resolve():
            hash_index[file_hash] = src
            continue

        if desired_dst.exists():
            try:
                existing_hash = sha256_file(desired_dst)
                if existing_hash == file_hash:
                    if delete_duplicates:
                        if progress_callback is not None:
                            progress_callback(index, total_files, src, "deleting duplicate")
                        delete_or_report(src, dry_run)
                        stats.duplicates_deleted += 1
                    else:
                        if duplicates_dir is not None:
                            duplicate_dst = unique_destination_path(duplicates_dir / src.name)
                            if progress_callback is not None:
                                progress_callback(index, total_files, src, "moving duplicate")
                            move_or_report(src, duplicate_dst, dry_run)
                        else:
                            print(f"KEEP DUPLICATE: {src} (same as {desired_dst})")
                        stats.duplicates_kept += 1
                    hash_index[file_hash] = desired_dst
                    continue
            except Exception as exc:
                print(f"WARN (could not hash destination): {desired_dst} ({exc})")

            desired_dst = unique_destination_path(desired_dst)

        if progress_callback is not None:
            progress_callback(index, total_files, src, "moving")
        move_or_report(src, desired_dst, dry_run)
        stats.organized += 1

        # Update index with final location for future duplicate checks.
        hash_index[file_hash] = desired_dst if not dry_run else src

    return stats


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sort photos/videos into year/month folders and remove duplicates.",
    )
    parser.add_argument("source", type=Path, help="Folder to scan recursively")
    parser.add_argument("destination", type=Path, help="Folder where sorted media should go")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would happen without moving/deleting files",
    )
    parser.add_argument(
        "--keep-duplicates",
        action="store_true",
        help="Do not delete duplicate files",
    )
    parser.add_argument(
        "--duplicates-dir",
        type=Path,
        default=None,
        help="Folder where kept duplicates are moved (used with --keep-duplicates)",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    source_dir: Path = args.source
    destination_dir: Path = args.destination

    if not source_dir.exists() or not source_dir.is_dir():
        parser.error(f"Source folder does not exist or is not a directory: {source_dir}")

    destination_dir.mkdir(parents=True, exist_ok=True)

    stats = sort_media(
        source_dir=source_dir,
        destination_dir=destination_dir,
        delete_duplicates=not args.keep_duplicates,
        dry_run=args.dry_run,
        duplicates_dir=(args.duplicates_dir if args.keep_duplicates else None),
    )

    print("\nSummary")
    print("-------")
    print(f"Scanned files:        {stats.scanned}")
    print(f"Organized files:      {stats.organized}")
    print(f"Duplicates deleted:   {stats.duplicates_deleted}")
    print(f"Duplicates kept:      {stats.duplicates_kept}")
    print(f"Skipped files:        {stats.skipped}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
