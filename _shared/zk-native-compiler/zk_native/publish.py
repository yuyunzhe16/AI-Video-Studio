"""Publish related files in order and roll back failed filesystem operations."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
from uuid import uuid4


def publish_files(pending: list[tuple[Path | None, Path]]) -> None:
    """Each pair is (staged, destination). A None source invalidates an old cache record."""
    for staged, dest in pending:
        if staged is not None and (not staged.is_file() or not staged.stat().st_size):
            raise OSError(f"Missing or empty staged output for {dest}")
    backups = {}
    published = []
    try:
        for _, dest in pending:
            if dest.exists():
                backup = dest.with_name(f".zk-rollback-{uuid4().hex}{dest.suffix}")
                backups[dest] = backup
                try:
                    os.link(dest, backup)
                except OSError:
                    # Some volumes do not support hard links.
                    shutil.copy2(dest, backup)
        for staged, dest in pending:
            if staged is None:
                dest.unlink(missing_ok=True)
            else:
                staged.replace(dest)
            published.append(dest)
    except BaseException as exc:
        for dest in reversed(published):
            backup = backups.pop(dest, None)
            try:
                if backup:
                    backup.replace(dest)
                else:
                    dest.unlink(missing_ok=True)
            except OSError as rollback_error:
                # Leave this backup intact if the destination became locked during rollback.
                exc.add_note(f"Rollback failed for {dest}, backup={backup}: {rollback_error}")
        raise
    finally:
        for backup in backups.values():
            backup.unlink(missing_ok=True)
