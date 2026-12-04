import pytest

from distube import ExtractorPlugin, PluginType, Song


class ExamplePlugin(ExtractorPlugin):
    async def validate(self, url):
        return url.startswith("https://")

    async def resolve(self, url, **options):
        return Song(
            {"source": "example", "id": "1", "url": url, "playFromSource": True, "plugin": self}
        )

    async def search_song(self, query, **options):
        return await self.resolve(f"https://example.test/{query}")

    async def get_stream_url(self, song):
        return song.url

    async def get_related_songs(self, song):
        return [song]


@pytest.mark.asyncio
async def test_async_plugin_and_camel_case_aliases():
    plugin = ExamplePlugin()
    assert plugin.type is PluginType.EXTRACTOR
    song = await plugin.searchSong("query")
    assert await plugin.getStreamURL(song) == "https://example.test/query"
    assert await plugin.getRelatedSongs(song) == [song]
    distube = object()
    plugin.init(distube)
    assert plugin.distube is distube
