
import os

from pathlib import Path


def list_files(directory, extensions):

    directory = Path(directory)

    if not directory.is_dir():
        return []

    files = []

    for item in directory.iterdir():

        try:

            if item.is_symlink():
                continue

            if not item.is_file():
                continue

            if item.suffix.lower() not in extensions:
                continue

            stat = item.stat()

            files.append({
                "name": item.name,
                "size": stat.st_size,
                "modified": stat.st_mtime
            })

        except OSError:
            continue

    files.sort(
        key=lambda item: item["modified"],
        reverse=True
    )

    return files


def get_safe_file(directory, filename, extensions):

    if not filename or filename in (".", ".."):
        return None

    # Solo se admiten nombres simples de archivo.
    if "/" in filename or "\\" in filename:
        return None

    if "\x00" in filename:
        return None

    if Path(filename).name != filename:
        return None

    if Path(filename).suffix.lower() not in extensions:
        return None

    directory = Path(directory).resolve()

    if not directory.is_dir():
        return None

    candidate = directory / filename

    try:

        if candidate.is_symlink():
            return None

        resolved = candidate.resolve(strict=True)

        if resolved.parent != directory:
            return None

        if not resolved.is_file():
            return None

        return resolved

    except (OSError, RuntimeError):
        return None


def delete_file(directory, filename, extensions):

    target = get_safe_file(
        directory,
        filename,
        extensions
    )

    if target is None:
        return False

    try:

        os.remove(target)

        return True

    except OSError:
        return False
