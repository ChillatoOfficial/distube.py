from types import SimpleNamespace

import pytest

from distube import DisTubeError, Playlist, Song, is_member_instance


def member():
    user = SimpleNamespace(id="1")
    return SimpleNamespace(id="1", user=user, guild=SimpleNamespace(id="2"))


def song(name="Song", duration=60, **extra):
    return Song(
        {
            "source": "TEST",
            "id": name.lower(),
            "name": name,
            "duration": duration,
            "playFromSource": True,
            "plugin": None,
            **extra,
        }
    )


def test_song_fields_and_aliases():
    value = song(isLive=True, ageRestricted=True)
    assert value.source == "test"
    assert value.duration == 0
    assert value.formatted_duration == "Live"
    assert value.formattedDuration == "Live"
    assert value.ageRestricted is True
    assert str(value) == "Song"


def test_playlist_links_songs_and_propagates_data():
    songs = [song("One", 60), song("Two", 65)]
    requester = member()
    playlist = Playlist(
        {"source": "TEST", "songs": songs, "name": "List"},
        member=requester,
        metadata={"request": 1},
    )
    assert playlist.duration == 125
    assert playlist.formatted_duration == "02:05"
    assert all(value.playlist is playlist for value in songs)
    assert all(value.member is requester for value in songs)
    assert all(value.metadata == {"request": 1} for value in songs)
    assert str(playlist) == "List (2 songs)"


def test_playlist_must_not_be_empty():
    with pytest.raises(DisTubeError, match="There is no valid video"):
        Playlist({"source": "test", "songs": []})


def test_stub_id_and_member_duck_typing():
    value = Song({"source": "test", "id": None, "playFromSource": True})
    assert value.id == ""
    discord_py_member = SimpleNamespace(id=1, guild=SimpleNamespace(id=2), name="member")
    assert is_member_instance(discord_py_member)
    value.member = discord_py_member
    assert value.member is discord_py_member
