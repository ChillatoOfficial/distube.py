import pytest

from distube import DisTubeError, check_invalid_key, format_duration, is_url


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (None, "00:00"),
        (0, "00:00"),
        (1, "00:01"),
        (59.99, "00:59"),
        (60.99, "01:00"),
        (5025, "01:23:45"),
        (91425, "25:23:45"),
    ],
)
def test_format_duration(seconds, expected):
    assert format_duration(seconds) == expected


def test_is_url():
    assert is_url("file://abc")
    assert is_url("http://localhost:1234")
    assert is_url("https://distube.js.org/")
    assert not is_url("https://")
    assert not is_url("sftp://abc")
    assert not is_url("not an url")


def test_check_invalid_key():
    check_invalid_key({"a": 1}, ["a"], "target")
    with pytest.raises(DisTubeError, match="'b' does not need"):
        check_invalid_key({"b": 1}, ["a"], "target")
