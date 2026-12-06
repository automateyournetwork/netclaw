"""Commit a CLI session change only if the caller still owns its previous cookie."""
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile


def main():
    record = Path(sys.argv[1])
    expected, replacement = json.load(sys.stdin)
    lock_fd = os.open(str(record) + ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd, "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            fd = os.open(record, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd) as stream:
                actual = json.load(stream)["cookie"]
        except FileNotFoundError:
            actual = None
        if actual != expected:
            return 1
        if replacement is None:
            if actual is not None:
                record.unlink()
            return 0
        temporary = None
        try:
            with tempfile.NamedTemporaryFile("w", dir=record.parent, delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(replacement, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, record)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyError, ValueError, OSError):
        sys.exit(1)
