import os
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def exclusive(path: Path):
    # The OS releases the lock even after an abnormal process exit.
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Журнал занят. Остановите сервер и другие операции с базой") from exc
        yield
