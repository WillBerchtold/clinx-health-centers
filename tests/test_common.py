from pathlib import Path

import pytest

from healthcenters.common import csv_bytes, json_bytes, read_csv, sha256_file, write_if_changed
from healthcenters.reader import Download, download, latest, record


def test_csv_is_plain_and_every_row_is_as_wide_as_the_header() -> None:
    assert csv_bytes(("a", "b"), [(1, None), ("x,y", "z")]) == b'a,b\n1,\n"x,y",z\n'
    with pytest.raises(ValueError, match="cells"):
        csv_bytes(("a", "b"), [(1,)])


def test_json_has_sorted_keys_and_a_final_line_end() -> None:
    assert json_bytes({"b": 1, "a": "é"}) == '{\n  "a": "é",\n  "b": 1\n}\n'.encode()


def test_a_file_is_written_only_when_it_changes(tmp_path: Path) -> None:
    target = tmp_path / "deep" / "t.csv"
    assert write_if_changed(target, b"a\n") is True
    assert write_if_changed(target, b"a\n") is False
    assert len(sha256_file(target)) == 64


def test_the_manifest_keeps_one_row_per_file(tmp_path: Path) -> None:
    def made(sha: str) -> Download:
        return Download("areas", "f.csv", "https://example.gov/f.csv", "", "2026-01-01T00:00:00Z",
                        3, sha, tmp_path / "f.csv")  # fmt: skip

    record(tmp_path, made("a" * 64))
    record(tmp_path, made("b" * 64))
    rows = read_csv(tmp_path / "sources" / "manifest.csv")
    assert [r["sha256"] for r in rows] == ["b" * 64]


def test_only_https_is_read_and_a_missing_download_says_what_to_run(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="https"):
        download(tmp_path, "areas", "f.csv", "http://example.gov/f.csv")
    with pytest.raises(FileNotFoundError, match="healthcenters fetch areas"):
        latest(tmp_path, "areas", "f.csv")
