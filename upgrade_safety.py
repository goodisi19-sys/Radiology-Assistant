"""Safe, one-time backup when a new packaged version opens an existing library.

The database and per-user glossary live outside the installation directory.
No installer or uninstaller is allowed to remove these files.
"""
from __future__ import annotations

import datetime as dt
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3


def _version(version_resource):
    """Unpackaged developer runs deliberately do not produce upgrade snapshots."""
    try:
        version = json.loads(Path(version_resource).read_text(encoding="utf-8-sig"))["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return version if isinstance(version, str) and version.strip() else None


def prepare_upgrade(data_directory, version_resource):
    """Back up the old DB *before* any new application migrations run.

    The caller invokes finish_upgrade only after successful library startup.
    The backup is a consistent SQLite online backup, not a file copy that
    might omit an uncheckpointed WAL journal.
    """
    folder = Path(data_directory)
    version = _version(version_resource)
    if not version:
        return None
    marker = folder / "last_build_version.txt"
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() == version:
        return version
    db = folder / "radiology_library.sqlite3"
    if db.is_file():
        backups = folder / "backups"
        backups.mkdir(parents=True, exist_ok=True)
        suffix = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        target = backups / ("before-upgrade-" + suffix + ".sqlite3")
        staging = target.with_suffix(".sqlite3.tmp")
        try:
            with closing(sqlite3.connect(str(db))) as original:
                with closing(sqlite3.connect(str(staging))) as snapshot:
                    original.backup(snapshot)
                    result = snapshot.execute("PRAGMA quick_check").fetchone()
                    if not result or result[0] != "ok":
                        raise sqlite3.DatabaseError("Upgrade backup failed integrity check")
            os.replace(staging, target)
        finally:
            staging.unlink(missing_ok=True)
    return version


def finish_upgrade(data_directory, version):
    """Mark a version successful only after the database opens and migrates."""
    if not version:
        return
    folder = Path(data_directory)
    marker = folder / "last_build_version.txt"
    temporary = marker.with_suffix(".tmp")
    temporary.write_text(version + "\n", encoding="utf-8")
    os.replace(temporary, marker)


def migrate_glossary(data_directory, installation_directory):
    """Move editable glossary out of the installation directory once.

    Neither a future update nor another migration may overwrite a glossary
    already edited in the profile. The original remains as a safety copy.
    """
    folder = Path(data_directory)
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / "med_glossary.json"
    old = Path(installation_directory) / "med_glossary.json"
    if not destination.exists() and old.is_file() and old.resolve() != destination.resolve():
        shutil.copy2(old, destination)
    return destination
