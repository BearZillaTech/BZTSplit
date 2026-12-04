import os

import pytest

import libbztsplit as hj
import libitunitsconversion as units
import bztsplit as cli


def make_file(path, size):
    path.write_bytes(os.urandom(size))
    return path


# ---------------------------------------------------------------- units

@pytest.mark.parametrize("text, expected", [
    ("5MiB", 5 * 1024 ** 2),
    ("5MB", 5_000_000),
    ("1.5GB", 1_500_000_000),
    ("1,5K", 1500),
    ("700k", 700_000),
    ("2mib", 2 * 1024 ** 2),
    ("1KiB", 1024),
    ("1YiB", 1024 ** 8),
    ("10", 10),
    ("10B", 10),
])
def test_get_bytes(text, expected):
    assert units.getBytes(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "5XB", "-5MB", "5..3MB", "MB5"])
def test_get_bytes_rejects_garbage(text):
    with pytest.raises(units.UnitError):
        units.getBytes(text)


@pytest.mark.parametrize("value, si, expected", [
    (0, True, "0B"),
    (999, True, "999B"),
    (1_500_000, True, "1.5MB"),
    (5 * 1024 ** 2, False, "5MiB"),
    (1024, False, "1KiB"),
])
def test_human_value(value, si, expected):
    assert units.getHumanValue(value, si) == expected


# ------------------------------------------------------- split and join

@pytest.mark.parametrize("buffer_size", [7, 1024 * 1024])  # tiny buffer hits the loop edges
@pytest.mark.parametrize("size", [1, 99, 100, 101, 250, 1000])
def test_round_trip(tmp_path, monkeypatch, size, buffer_size):
    monkeypatch.setattr(hj, "BUFFER_SIZE", buffer_size)
    src = make_file(tmp_path / "data.bin", size)

    parts = hj.split(src, None, 100)

    assert len(parts) == -(-size // 100)  # ceiling division
    assert [p.name for p in parts] == ["data.bin.%03d" % n for n in range(1, len(parts) + 1)]
    assert all(p.stat().st_size == 100 for p in parts[:-1])

    out = tmp_path / "out"
    joined = hj.join(parts[0], out)
    assert joined == out / "data.bin"
    assert joined.read_bytes() == src.read_bytes()


def test_split_creates_output_directory(tmp_path):
    src = make_file(tmp_path / "data.bin", 300)
    parts = hj.split(src, tmp_path / "a" / "b", 100)
    assert all(p.parent == tmp_path / "a" / "b" for p in parts)


def test_split_rejects_bad_input(tmp_path):
    empty = tmp_path / "empty.bin"
    empty.write_bytes(b"")
    src = make_file(tmp_path / "data.bin", 10)
    with pytest.raises(hj.BZTSplitError):
        hj.split(tmp_path / "missing.bin", None, 10)
    with pytest.raises(hj.BZTSplitError):
        hj.split(empty, None, 10)
    with pytest.raises(hj.BZTSplitError):
        hj.split(src, None, 0)


def test_split_refuses_overwrite_and_force_removes_stale_parts(tmp_path):
    src = make_file(tmp_path / "data.bin", 1000)
    hj.split(src, None, 100)  # 10 parts
    with pytest.raises(hj.BZTSplitError, match="--force"):
        hj.split(src, None, 100)

    parts = hj.split(src, None, 500, force=True)  # 2 parts, the 8 old ones must be gone
    assert len(parts) == 2
    assert sorted(p.name for p in tmp_path.glob("data.bin.*")) == ["data.bin.001", "data.bin.002"]


def test_join_reports_missing_part_and_leaves_nothing_behind(tmp_path):
    src = make_file(tmp_path / "data.bin", 300)
    parts = hj.split(src, None, 100)
    parts[1].unlink()
    out = tmp_path / "out"
    with pytest.raises(hj.BZTSplitError, match=r"data\.bin\.002"):
        hj.join(parts[0], out)
    assert not list(out.glob("*"))


@pytest.mark.parametrize("name", ["data.bin", "data.bin.002", "data.001.bak"])
def test_join_requires_first_part(tmp_path, name):
    make_file(tmp_path / name, 10)
    with pytest.raises(hj.BZTSplitError, match=r"\.001"):
        hj.join(tmp_path / name, None)


def test_join_refuses_overwrite(tmp_path):
    src = make_file(tmp_path / "data.bin", 300)
    parts = hj.split(src, None, 100)
    with pytest.raises(hj.BZTSplitError, match="--force"):
        hj.join(parts[0], None)  # data.bin already exists next to the parts
    hj.join(parts[0], None, force=True)
    assert not (tmp_path / "data.bin.tmp").exists()


# ------------------------------------------------- failure and cleanup

def test_split_removes_partial_parts_on_interrupt(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 500)
    real_copy = hj._copy
    calls = []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 3:
            raise KeyboardInterrupt
        return real_copy(*args, **kwargs)

    monkeypatch.setattr(hj, "_copy", flaky)
    with pytest.raises(KeyboardInterrupt):
        hj.split(src, None, 100)
    assert not list(tmp_path.glob("data.bin.*"))


def test_join_leaves_no_target_or_tmp_on_failure(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 300)
    parts = hj.split(src, None, 100)
    out = tmp_path / "out"

    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(hj, "_copy", boom)
    with pytest.raises(RuntimeError):
        hj.join(parts[0], out)
    assert not list(out.glob("*"))


# ----------------------------------------------------------- verify

def test_verify_succeeds_on_good_data(tmp_path):
    src = make_file(tmp_path / "data.bin", 1000)
    parts = hj.split(src, None, 300, verify=True)
    assert hj.join(parts[0], tmp_path / "out", verify=True).read_bytes() == src.read_bytes()


def test_verify_failure_cleans_up_split(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 500)
    counter = iter(range(100))
    monkeypatch.setattr(hj, "_digest", lambda paths: next(counter).to_bytes(1, "big"))
    with pytest.raises(hj.BZTSplitError, match="verification failed"):
        hj.split(src, None, 100, verify=True)
    assert not list(tmp_path.glob("data.bin.*"))


def test_verify_failure_cleans_up_join(tmp_path, monkeypatch):
    src = make_file(tmp_path / "data.bin", 500)
    parts = hj.split(src, None, 100)
    out = tmp_path / "out"
    counter = iter(range(100))
    monkeypatch.setattr(hj, "_digest", lambda paths: next(counter).to_bytes(1, "big"))
    with pytest.raises(hj.BZTSplitError, match="verification failed"):
        hj.join(parts[0], out, verify=True)
    assert not list(out.glob("*"))


# --------------------------------------------------------- progress

def test_progress_reaches_total(tmp_path):
    src = make_file(tmp_path / "data.bin", 2500)
    seen = []
    parts = hj.split(src, None, 1000, progress=lambda done, total: seen.append((done, total)))
    assert seen[-1] == (2500, 2500)

    seen.clear()
    hj.join(parts[0], tmp_path / "out", progress=lambda done, total: seen.append((done, total)))
    assert seen[-1] == (2500, 2500)


# -------------------------------------------------------------- CLI

def test_cli_round_trip(tmp_path, capsys):
    src = make_file(tmp_path / "data.bin", 2500)
    out = tmp_path / "out"
    assert cli.main(["-s", "-w", "1KiB", "--verify", str(src)]) == 0
    assert "Verification OK" in capsys.readouterr().out
    assert cli.main(["-j", "-o", str(out), "-q", str(tmp_path / "data.bin.001")]) == 0
    assert (out / "data.bin").read_bytes() == src.read_bytes()


def test_cli_errors_go_to_stderr_with_exit_code_1(tmp_path, capsys):
    assert cli.main(["-s", "-w", "5MiB", str(tmp_path / "nope.bin")]) == 1
    assert "does not exist" in capsys.readouterr().err
    src = make_file(tmp_path / "data.bin", 10)
    assert cli.main(["-s", "-w", "5XB", str(src)]) == 1
    assert "unit" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [
    ["-s", "x.bin"],              # split without --weight
    ["-s", "-j", "-w", "1K", "x"],  # both modes
    ["x.bin"],                    # no mode
])
def test_cli_usage_errors_exit_2(argv):
    with pytest.raises(SystemExit) as info:
        cli.main(argv)
    assert info.value.code == 2
