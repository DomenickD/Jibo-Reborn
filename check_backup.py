"""Record and compare file fingerprints for a local backup, without changing it."""
import hashlib
import json
import sys
from pathlib import Path


def inventory(root):
    files = {}
    for folder, dirs, names in root.walk(on_error=raise_error):
        for name in dirs + names:
            p = folder / name
            if p.is_symlink() or p.is_junction():
                raise ValueError(f"Cannot check linked item {p}")
        for name in names:
            p = folder / name
            before = p.stat()
            with p.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            after = p.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError(f"File changed during check: {p}")
            files[p.relative_to(root).as_posix()] = [after.st_size, digest]
    if not any(size for size, _ in files.values()):
        raise ValueError("No nonempty files found. No baseline created.")
    return files


def raise_error(error):
    raise error


def main(folder):
    root = Path(folder).resolve(strict=True)
    if not root.is_dir() or root.parent == root:
        raise ValueError("Select one backup folder.")
    manifest = root.with_name(root.name + ".sha256.json")
    current = inventory(root)
    print(f"Checked {len(current)} files. This cannot prove completeness or restorability.")
    if not manifest.exists():
        with manifest.open("x", encoding="utf8") as out:
            json.dump(current, out, indent=2, sort_keys=True)
        print(f"Saved initial SHA-256 record beside the folder. Keep a separate copy of {manifest}")
        return 0
    expected = json.loads(manifest.read_text(encoding="utf8"))
    if not isinstance(expected, dict) or not expected:
        raise ValueError("Invalid baseline.")
    if expected == current:
        print("All files match the saved record.")
        return 0
    for key in sorted(current.keys() | expected.keys()):
        if key not in current:
            print("Missing", key)
        elif key not in expected:
            print("Added", key)
        elif expected[key] != current[key]:
            print("Changed", key)
    print("Mismatch. Saved record left unchanged.")
    return 1


if __name__ == "__main__":
    if len(sys.argv) > 1:
        selected = sys.argv[1]
    else:
        from tkinter import filedialog
        selected = filedialog.askdirectory(title="Select one completed backup folder to record or compare")
    if selected:
        try:
            sys.exit(main(selected))
        except (ValueError, OSError) as exc:
            sys.exit(f"Check failed. {exc}")
