"""Real temporary files plus deterministic short-transfer and failure injection."""

import errno
import io
import os
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock, call, patch

import pytest

from vectorforge.core.exceptions import CorruptStorageError, StorageError, ValidationError
from vectorforge.storage import binary_file as module
from vectorforge.storage.binary_file import BinaryFile


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "résumé.bin"


@pytest.fixture
def file(path: Path) -> Iterator[BinaryFile]:
    with BinaryFile.create(path) as handle:
        handle.append(b"abcdef")
        yield handle


def test_create_reopen_and_exclusive(path: Path) -> None:
    with BinaryFile.create(str(path)) as f:
        assert not f.closed and f.size() == 0
        assert f.read_exact(0, 0) == b""
        f.write_all(0, b"")
        assert f.append(b"") == f.append(b"\x00\xff") == 0
        assert f.append(bytearray(b"123")) == 2
        assert f.append(memoryview(b"\r\n")) == 5
        assert f.append(b"") == f.size() == path.stat().st_size == 7
    assert f.closed
    f.close()
    with pytest.raises(StorageError) as caught:
        BinaryFile.create(path)
    assert isinstance(caught.value.__cause__, FileExistsError)
    with BinaryFile.open(path, writable=True) as f:
        assert f.read_exact(0, 7) == b"\x00\xff123\r\n"
        f.write_all(2, b"ABC")
        assert f.size() == 7
        f.write_all(6, b"end")
        f.write_all(0, b"X")
        assert f.read_exact(1, 4) == b"\xffABC"
        assert f.append(b"!") == 9
    with BinaryFile.open(path) as f:
        assert f.read_exact(0, 10) == b"X\xffABC\rend!"


def test_resize(file: BinaryFile, path: Path) -> None:
    file.truncate(3)
    assert file.size() == 3 and file.read_exact(0, 3) == b"abc"
    file.truncate(9)
    assert file.size() == 9
    assert file.read_exact(0, 3) == b"abc"
    file.write_all(3, b"123456")
    assert file.append(b"7") == 9
    assert path.read_bytes() == b"abc1234567"
    file.truncate(0)
    assert file.size() == 0 and file.append(b"new") == 0


@pytest.mark.parametrize("offset,length", [(6, 1), (7, 0), (4, 3), (0, 2**63-1)])
def test_eof(file: BinaryFile, offset: int, length: int) -> None:
    with pytest.raises(CorruptStorageError, match="EOF"):
        file.read_exact(offset, length)
    assert file.read_exact(6, 0) == b""
    assert file.read_exact(4, 2) == b"ef"


@pytest.mark.parametrize("bad", [-1, 2**63, False, True, 1.0, "1", None])
def test_invalid_positions(file: BinaryFile, bad: object) -> None:
    for operation, args in [(file.read_exact, (bad, 0)), (file.read_exact, (0, bad)),
                            (file.write_all, (bad, b"z")), (file.truncate, (bad,))]:
        with pytest.raises(ValidationError):
            operation(*args)
    assert file.size() == 6 and file.read_exact(0, 6) == b"abcdef"


def test_ranges(file: BinaryFile) -> None:
    with pytest.raises(ValidationError, match="end offset"):
        file.read_exact(2**63-1, 1)
    for data in (b"", b"x"):
        with pytest.raises(ValidationError, match="offset"):
            file.write_all(7, data)
    file.write_all(6, b"")
    assert file.read_exact(0, 6) == b"abcdef"


@pytest.mark.parametrize("bad", ["data", 3, True, None, [1], memoryview(b"abcd")[::2]])
def test_invalid_data(file: BinaryFile, bad: object) -> None:
    with pytest.raises(ValidationError):
        file.append(bad)
    with pytest.raises(ValidationError):
        file.write_all(0, bad)
    assert file.size() == 6 and file.read_exact(0, 6) == b"abcdef"


def test_buffer_lifetime(file: BinaryFile) -> None:
    data = bytearray(b"1234")
    with memoryview(data).cast("H") as view:
        file.write_all(0, view)
    with pytest.raises(ValidationError):
        file.append(view)
    data.extend(b"5")
    assert file.read_exact(0, 6) == b"1234ef"


@pytest.mark.parametrize("bad", ["", "a\x00b", 0, None, True, b"path"])
def test_invalid_path(bad: object) -> None:
    with pytest.raises(ValidationError):
        BinaryFile.open(bad)
    with pytest.raises(ValidationError):
        BinaryFile.create(bad)


@pytest.mark.parametrize("flag", ["w", 1, None])
def test_invalid_modes(path: Path, flag: object) -> None:
    with pytest.raises(ValidationError):
        BinaryFile.open(path, writable=flag)
    with pytest.raises(ValidationError):
        BinaryFile(path, create=flag)
    assert not path.exists()


def test_missing(path: Path) -> None:
    for flag in (True, False):
        with pytest.raises(StorageError) as caught:
            BinaryFile.open(path, writable=flag)
        assert isinstance(caught.value.__cause__, FileNotFoundError)
    with pytest.raises(StorageError):
        BinaryFile.create(path / "child")
    assert not path.exists()


def test_read_only(path: Path) -> None:
    path.write_bytes(b"x")
    with BinaryFile.open(path) as f:
        for operation, args in [(f.write_all, (0, b"x")), (f.append, (b"",)),
                                (f.truncate, (0,)), (f.flush_and_sync, ())]:
            with pytest.raises(StorageError, match="read-only"):
                operation(*args)
        f.flush()
        assert f.read_exact(0, 1) == b"x"
    assert path.read_bytes() == b"x"


def test_context_failure(path: Path) -> None:
    with pytest.raises(RuntimeError, match="body"):
        with BinaryFile.create(path) as f:
            raise RuntimeError("body")
    assert f.closed
    for operation, args in [(f.size, ()), (f.flush, ()), (f.flush_and_sync, ()),
                            (f.read_exact, (0, 0)), (f.write_all, (0, b"")),
                            (f.append, (b"",)), (f.truncate, (0,)), (f.__enter__, ())]:
        with pytest.raises(StorageError, match="closed"):
            operation(*args)
    path.unlink()


def test_short_transfers(file: BinaryFile, path: Path) -> None:
    raw = file._file
    with patch.object(file, "_file", wraps=raw) as proxy:
        proxy.closed = False
        proxy.seek.side_effect = [InterruptedError(), 0]
        proxy.read.side_effect = [b"ab", InterruptedError(), b"c", b"def"]
        assert file.read_exact(0, 6) == b"abcdef"
        assert proxy.read.call_args_list == [call(6), call(4), call(4), call(3)]
        proxy.seek.side_effect = raw.seek
        attempts = []

        def short_write(data: memoryview) -> int:
            attempts.append(bytes(data))
            if len(attempts) == 2:
                raise InterruptedError()
            return raw.write(data[:2])

        proxy.write.side_effect = short_write
        assert file.append(b"12345") == 6
        assert attempts == [b"12345", b"345", b"345", b"5"]
    assert path.read_bytes() == b"abcdef12345"


@pytest.mark.parametrize("count", [0, None])
def test_no_progress(file: BinaryFile, count: int | None) -> None:
    with patch.object(file, "_file", wraps=file._file) as proxy:
        proxy.closed = False
        proxy.write.return_value = count
        with pytest.raises(StorageError, match="progress"):
            file.append(b"x")
        proxy.read.side_effect = [b"a", b""]
        with pytest.raises(CorruptStorageError, match="EOF"):
            file.read_exact(0, 2)
        proxy.read.side_effect = [None]
        with pytest.raises(StorageError, match="block"):
            file.read_exact(0, 1)


def test_multiblock(file: BinaryFile, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "_READ_BLOCK", 2)
    assert file.read_exact(1, 5) == b"bcdef"


def test_partial_failure_does_not_replay(file: BinaryFile, path: Path) -> None:
    raw = file._file
    failure = OSError(errno.ENOSPC, "full")

    def fail_after_prefix(data: memoryview) -> int:
        if len(data) == 4:
            return raw.write(data[:2])
        raise failure

    with patch.object(file, "_file", wraps=raw) as proxy:
        proxy.closed = False
        proxy.write.side_effect = fail_after_prefix
        with pytest.raises(StorageError) as caught:
            file.write_all(1, b"1234")
        assert caught.value.__cause__ is failure
        assert proxy.write.call_count == 2
    assert path.read_bytes() == b"a12def"


def test_interrupted_close_not_retried(file: BinaryFile) -> None:
    with patch.object(file, "_file", wraps=file._file) as proxy:
        proxy.closed = False
        proxy.close.side_effect = [InterruptedError(), None]
        with pytest.raises(StorageError, match="close") as caught:
            file.close()
        assert isinstance(caught.value.__cause__, InterruptedError)
        proxy.close.assert_called_once_with()


def test_flush_order(file: BinaryFile) -> None:
    file.flush_and_sync()  # Exercise the real OS once.
    events = Mock()
    with patch.object(file, "_file", wraps=file._file) as proxy, patch.object(os, "fsync") as sync:
        proxy.closed = False
        events.attach_mock(proxy.flush, "flush")
        events.attach_mock(sync, "sync")
        sync.side_effect = [InterruptedError(), None]
        file.flush()
        sync.assert_not_called()
        fd = proxy.fileno()
        file.flush_and_sync()
        assert events.mock_calls == [call.flush(), call.flush(), call.sync(fd), call.sync(fd)]
        proxy.flush.side_effect = OSError("failure")
        with pytest.raises(StorageError, match="flush"):
            file.flush_and_sync()
        assert sync.call_count == 2


@pytest.mark.parametrize("method", ["read", "write", "seek", "truncate", "flush", "close"])
def test_io_errors(file: BinaryFile, method: str) -> None:
    failure = OSError(errno.EIO, "fault")
    with patch.object(file, "_file", wraps=file._file) as proxy:
        proxy.closed = False
        getattr(proxy, method).side_effect = failure
        operations = dict(read=lambda: file.read_exact(0, 2), write=lambda: file.append(b"x"),
                          seek=lambda: file.write_all(0, b"x"), truncate=lambda: file.truncate(0),
                          flush=file.flush, close=file.close)
        with pytest.raises(StorageError, match=method) as caught:
            operations[method]()
        assert type(caught.value) is StorageError and caught.value.__cause__ is failure


def test_os_failures(file: BinaryFile, path: Path) -> None:
    for obj, name, operation in [(os, "fsync", file.flush_and_sync), (os, "fstat", file.size),
                                 (io, "FileIO", lambda: BinaryFile.open(path))]:
        error = PermissionError("denied")
        with patch.object(obj, name, side_effect=error):
            with pytest.raises(StorageError) as caught:
                operation()
            assert caught.value.__cause__ is error
