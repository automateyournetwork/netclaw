"""Private per-component install logs (spec 153 FR-035: failures are reported with logs).

Each component attempt writes its stdout and stderr to
<home>/.setup/logs/component-<id>.log: a 0600 file inside the owned home, never
outside it. A new attempt starts a fresh log. After the attempt, the log is cut
to its last LOG_LIMIT bytes and recorded as an owned artifact, so engine cleanup
removes it with the rest of the installation.
"""
import os
import re

from setup_state import Conflict, directory

LOG_LIMIT = 256 * 1024
NAME = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')


def component_log(deploy, component):
    if not NAME.fullmatch(component or ''):
        raise Conflict('component_log_name_invalid')
    path = deploy.root / '.setup/logs' / ('component-' + component + '.log')
    with directory(path.parent, create=True, private=True) as parent:
        try:
            os.unlink(path.name, dir_fd=parent)
        except FileNotFoundError:
            pass
    return path


def record_log(effect, context, deploy, path):
    """Bound the log and record it; a missing log (nothing ran) is not an error."""
    with directory(path.parent) as parent:
        try:
            fd = os.open(path.name, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
        except FileNotFoundError:
            return None
        try:
            size = os.fstat(fd).st_size
            os.lseek(fd, max(0, size - LOG_LIMIT), os.SEEK_SET)
            data = b''
            while len(data) < LOG_LIMIT:
                chunk = os.read(fd, LOG_LIMIT - len(data))
                if not chunk:
                    break
                data += chunk
            if size > LOG_LIMIT:
                data = b'[earlier output omitted]\n' + data
                os.ftruncate(fd, 0)
                os.lseek(fd, 0, os.SEEK_SET)
                os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
    context['artifactIntent'](effect['id'], [deploy.artifact(path, data, 'file')])
    return path
