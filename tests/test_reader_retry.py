import io
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from healthcenters import reader

URL = "https://example.gov/f.csv"


class Answer(io.BytesIO):
    """A download that answers with some bytes."""

    def __enter__(self) -> "Answer":
        return self


def serve(monkeypatch: pytest.MonkeyPatch, outcomes: list[BaseException | bytes]) -> list[str]:
    """Make each request take the next outcome; return the list of waits."""
    waits: list[float] = []
    asked: list[str] = []

    def fake(request: urllib.request.Request, timeout: float) -> Answer:
        asked.append(request.full_url)
        outcome = outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return Answer(outcome)

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    monkeypatch.setattr(time, "sleep", waits.append)
    return asked


def refusal(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(URL, code, "no", None, None)  # type: ignore[arg-type]


def test_a_timeout_and_a_5xx_are_asked_again_and_then_succeed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = serve(monkeypatch, [TimeoutError("slow"), refusal(503), b"a,b\n"])
    got = reader.download(tmp_path, "g", "f.csv", URL, day="2026-01-01")
    assert len(asked) == 3
    assert got.path.read_bytes() == b"a,b\n"


def test_three_failures_stop_with_a_plain_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = serve(monkeypatch, [TimeoutError("slow")] * 3)
    with pytest.raises(reader.RefusedError, match="3 tries"):
        reader.download(tmp_path, "g", "f.csv", URL, day="2026-01-01")
    assert len(asked) == 3


@pytest.mark.parametrize("code", [401, 403, 429])
def test_a_refusal_is_asked_only_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    asked = serve(monkeypatch, [refusal(code), b"never used"])
    with pytest.raises(reader.RefusedError, match=str(code)):
        reader.download(tmp_path, "g", "f.csv", URL, day="2026-01-01")
    assert len(asked) == 1
