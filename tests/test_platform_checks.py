"""Windows long path check and free disk space check.

The Windows behaviour is simulated (fake registry, patched platform test), so
these tests run the same way on Linux, macOS and Windows.
"""

import collections
import os
import sys
import types

import pytest

import libbztsplit as hj
import bztsplit as cli

LONG = "x" * 300  # longer than any Windows limit
Usage = collections.namedtuple("Usage", "total used free")


def make_file(path, size):
    path.write_bytes(os.urandom(size))
    return path


# ------------------------------------------------------------ test doubles

def fake_windows(monkeypatch, long_paths):
    """Pretend to be Windows with long path support on or off."""
    monkeypatch.setattr(hj, "_is_windows", lambda: True)
    monkeypatch.setattr(hj, "long_paths_enabled", lambda: long_paths)


class FakeKey:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeWinreg(types.ModuleType):
    """Just enough of the winreg module for the long path functions."""

    HKEY_LOCAL_MACHINE = "HKLM"
    KEY_SET_VALUE = 2
    REG_DWORD = 4

    def __init__(self, value=None, deny=False):
        super().__init__("winreg")
        self.value = value
        self.deny = deny

    def OpenKey(self, root, path):
        return FakeKey()

    def QueryValueEx(self, key, name):
        if self.value is None:
            raise FileNotFoundError(name)
        return self.value, self.REG_DWORD

    def CreateKeyEx(self, root, path, reserved, access):
        if self.deny:
            raise PermissionError(5, "Access is denied")
        return FakeKey()

    def SetValueEx(self, key, name, reserved, kind, value):
        self.value = value


def install_fake_winreg(monkeypatch, **kwargs):
    fake = FakeWinreg(**kwargs)
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(hj, "_is_windows", lambda: True)
    return fake


def fake_disk(monkeypatch, free):
    monkeypatch.setattr(hj.shutil, "disk_usage", lambda path: Usage(10 ** 12, 0, free))


# ------------------------------------------------------ long path check

def test_long_path_rejected_on_windows_without_support(monkeypatch):
    fake_windows(monkeypatch, False)
    with pytest.raises(hj.BZTSplitError) as info:
        hj._check_long_paths([LONG])
    message = str(info.value)
    assert "the limit is 259" in message
    assert "--enable-long-paths" in message  # the one-step fix
    assert "LongPathsEnabled" in message  # the manual fix
    assert "-o" in message  # the shorter-path fix


def test_long_path_allowed_when_support_is_on(monkeypatch):
    fake_windows(monkeypatch, True)
    hj._check_long_paths([LONG], [LONG])


def test_long_path_ignored_off_windows(monkeypatch):
    monkeypatch.setattr(hj, "_is_windows", lambda: False)
    hj._check_long_paths([LONG], [LONG])


def test_extended_length_prefix_is_exempt(monkeypatch):
    fake_windows(monkeypatch, False)
    hj._check_long_paths(["\\\\?\\C:\\" + LONG])


def test_short_paths_never_read_the_registry(monkeypatch):
    monkeypatch.setattr(hj, "_is_windows", lambda: True)

    def boom():
        raise AssertionError("registry should not be read for short paths")

    monkeypatch.setattr(hj, "long_paths_enabled", boom)
    hj._check_long_paths(["short.bin"], ["somedir"])


def test_folder_limit_is_stricter_than_file_limit(monkeypatch):
    fake_windows(monkeypatch, False)
    path = os.path.join(os.getcwd(), "y" * (250 - len(os.getcwd()) - 1))  # 250 characters
    hj._check_long_paths([path])  # fine as a file (limit 259)
    with pytest.raises(hj.BZTSplitError, match="limit is 247"):
        hj._check_long_paths([], [path])  # too long to create as a folder


def test_too_long_input_is_reported_as_too_long_not_missing(tmp_path, monkeypatch):
    fake_windows(monkeypatch, False)
    with pytest.raises(hj.BZTSplitError, match="too long"):
        hj.split(tmp_path / ("d" * 300) / "data.bin", None, 10)
    with pytest.raises(hj.BZTSplitError, match="too long"):
        hj.join(tmp_path / ("d" * 300) / "data.bin.001", None)


def test_split_stops_before_creating_a_too_long_output_folder(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 100)
    fake_windows(monkeypatch, False)
    out = tmp_path / ("a" * 100) / ("b" * 100) / ("c" * 100)
    with pytest.raises(hj.BZTSplitError, match="too long"):
        hj.split(src, out, 10)
    assert not list(tmp_path.glob("data.bin.*"))


def test_join_stops_on_a_too_long_target(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 100)
    parts = hj.split(src, None, 50)
    fake_windows(monkeypatch, False)
    out = tmp_path / ("a" * 100) / ("b" * 100) / ("c" * 100)
    with pytest.raises(hj.BZTSplitError, match="too long"):
        hj.join(parts[0], out)


# ------------------------------------------- enabling long path support

def test_long_paths_enabled_is_none_off_windows(monkeypatch):
    monkeypatch.setattr(hj, "_is_windows", lambda: False)
    assert hj.long_paths_enabled() is None


def test_enable_long_paths_refuses_off_windows(monkeypatch):
    monkeypatch.setattr(hj, "_is_windows", lambda: False)
    with pytest.raises(hj.BZTSplitError, match="Windows"):
        hj.enable_long_paths()


def test_enable_long_paths_sets_the_registry_value(monkeypatch):
    fake = install_fake_winreg(monkeypatch)
    assert hj.long_paths_enabled() is False  # value missing means off
    assert hj.enable_long_paths() is True
    assert fake.value == 1
    assert hj.long_paths_enabled() is True
    assert hj.enable_long_paths() is False  # already on, nothing to change


def test_enable_long_paths_without_admin_rights(monkeypatch):
    fake = install_fake_winreg(monkeypatch, deny=True)
    with pytest.raises(hj.BZTSplitError, match="Administrator"):
        hj.enable_long_paths()
    assert fake.value is None


def test_cli_enable_long_paths(monkeypatch, capsys):
    fake = install_fake_winreg(monkeypatch)
    assert cli.main(["--enable-long-paths"]) == 0
    assert "new terminal" in capsys.readouterr().out
    assert fake.value == 1
    assert cli.main(["--enable-long-paths"]) == 0
    assert "already" in capsys.readouterr().out


def test_cli_enable_long_paths_without_admin_rights(monkeypatch, capsys):
    install_fake_winreg(monkeypatch, deny=True)
    assert cli.main(["--enable-long-paths"]) == 1
    assert "Administrator" in capsys.readouterr().err


def test_cli_enable_long_paths_off_windows(monkeypatch, capsys):
    monkeypatch.setattr(hj, "_is_windows", lambda: False)
    assert cli.main(["--enable-long-paths"]) == 1
    assert "Windows" in capsys.readouterr().err


def test_cli_still_requires_a_path_for_split_and_join():
    for mode in ("-j", "-s"):
        with pytest.raises(SystemExit) as info:
            cli.main([mode])
        assert info.value.code == 2


# ------------------------------------------------------ free disk space

def test_split_refuses_when_the_disk_is_too_small(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 1000)
    fake_disk(monkeypatch, 999)
    with pytest.raises(hj.BZTSplitError, match="not enough free space") as info:
        hj.split(src, None, 100)
    assert "--no-space-check" in str(info.value)
    assert not list(tmp_path.glob("data.bin.*"))


def test_split_works_with_exactly_enough_space(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 1000)
    fake_disk(monkeypatch, 1000)
    assert len(hj.split(src, None, 100)) == 10


def test_space_check_can_be_skipped(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 1000)
    fake_disk(monkeypatch, 0)
    assert len(hj.split(src, None, 500, check_space=False)) == 2


def test_force_counts_the_old_parts_as_free_space(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 1000)
    hj.split(src, None, 100)  # 1000 bytes of old parts
    fake_disk(monkeypatch, 0)  # nothing free, but the old parts are about to go
    assert len(hj.split(src, None, 500, force=True)) == 2


def test_failed_space_check_keeps_the_old_parts(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 1000)
    hj.split(src, None, 100)
    src.write_bytes(os.urandom(1500))  # bigger than what the old parts would free
    fake_disk(monkeypatch, 0)
    with pytest.raises(hj.BZTSplitError, match="not enough free space"):
        hj.split(src, None, 100, force=True)
    assert len(list(tmp_path.glob("data.bin.*"))) == 10  # nothing was deleted


def test_join_refuses_when_the_disk_is_too_small(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 300)
    parts = hj.split(src, None, 100)
    out = tmp_path / "out"
    fake_disk(monkeypatch, 299)
    with pytest.raises(hj.BZTSplitError, match="not enough free space"):
        hj.join(parts[0], out)
    assert not list(out.glob("*"))


def test_join_works_with_exactly_enough_space(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 300)
    parts = hj.split(src, None, 100)
    fake_disk(monkeypatch, 300)
    assert hj.join(parts[0], tmp_path / "out").read_bytes() == src.read_bytes()


def test_unreadable_disk_usage_does_not_block_the_job(tmp_path, monkeypatch):
    def broken(path):
        raise OSError("not supported here")

    monkeypatch.setattr(hj.shutil, "disk_usage", broken)
    src = make_file(tmp_path / "data.bin", 300)
    parts = hj.split(src, None, 100)
    assert hj.join(parts[0], tmp_path / "out").read_bytes() == src.read_bytes()


def test_cli_no_space_check_flag(tmp_path, monkeypatch, capsys):
    src = make_file(tmp_path / "data.bin", 1000)
    fake_disk(monkeypatch, 0)
    assert cli.main(["-s", "-w", "300", str(src)]) == 1
    assert "not enough free space" in capsys.readouterr().err
    assert cli.main(["-s", "-w", "300", "--no-space-check", str(src)]) == 0
