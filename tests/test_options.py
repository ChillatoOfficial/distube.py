import pytest

from distube import DisTubeError, Options


def test_default_options():
    options = Options()
    assert options.plugins == []
    assert options.emit_new_song_only is False
    assert options.save_previous_songs is True
    assert options.join_new_voice_channel is True
    assert options.ffmpeg.path == "ffmpeg"
    assert options.ffmpeg.args == {"global": {}, "input": {}, "output": {}}


def test_camel_case_input_and_aliases():
    options = Options({"emitNewSongOnly": True, "joinNewVoiceChannel": False})
    assert options.emit_new_song_only is True
    assert options.emitNewSongOnly is True
    assert options.join_new_voice_channel is False


def test_options_validation():
    with pytest.raises(DisTubeError, match="Expected 'object'"):
        Options(1)
    with pytest.raises(DisTubeError, match="invalidKey"):
        Options({"invalidKey": True})
    with pytest.raises(DisTubeError, match="Array<Plugin>"):
        Options({"plugins": None})
    with pytest.raises(DisTubeError, match="ffmpeg.path"):
        Options({"ffmpeg": {"path": 1}})
