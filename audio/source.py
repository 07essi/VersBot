import asyncio
import re
import shutil
import discord
import yt_dlp

node_bin = shutil.which("node") or shutil.which("nodejs")
js_runtimes_cfg = {"node": {"path": node_bin}} if node_bin else None

YTDL_OPTIONS = {
    "format": "bestaudio/best",
    "extractaudio": True,
    "audioformat": "opus",
    "outtmpl": "%(extractor)s-%(id)s-%(title)s.%(ext)s",
    "restrictfilenames": True,
    "noplaylist": True,
    "nocheckcertificate": True,
    "ignoreerrors": False,
    "logtostderr": False,
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch",
    "source_address": "0.0.0.0",
}
if js_runtimes_cfg:
    YTDL_OPTIONS["js_runtimes"] = js_runtimes_cfg

FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",
}

ytdl = yt_dlp.YoutubeDL(YTDL_OPTIONS)

def format_duration(seconds: int | float | None) -> str:
    if not seconds:
        return "Live / Unknown"
    seconds = int(seconds)
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"

class Track:
    def __init__(self, data: dict, requester: discord.Member | None = None):
        self.data = data
        self.title = data.get("title", "Unknown Title")
        self.uploader = data.get("uploader") or data.get("artist") or "Unknown Artist"
        self.webpage_url = data.get("webpage_url") or data.get("url") or ""
        self.stream_url = data.get("url")
        self.duration = data.get("duration", 0)
        self.thumbnail = data.get("thumbnail") or ""
        self.requester = requester

    @property
    def duration_formatted(self) -> str:
        return format_duration(self.duration)

    @classmethod
    async def create_source(cls, track: "Track", volume: float = 0.5) -> discord.PCMVolumeTransformer:
        # If stream_url expired or wasn't extracted directly, refresh it
        loop = asyncio.get_running_loop()
        stream_url = track.stream_url
        if not stream_url or "manifest.googlevideo.com" in stream_url:
            data = await loop.run_in_executor(None, lambda: ytdl.extract_info(track.webpage_url, download=False))
            stream_url = data["url"]

        source = discord.FFmpegPCMAudio(stream_url, **FFMPEG_OPTIONS)
        return discord.PCMVolumeTransformer(source, volume=volume)

    @classmethod
    async def from_query(cls, query: str, requester: discord.Member | None = None) -> list["Track"]:
        """Search or resolve URL to a list of tracks."""
        loop = asyncio.get_running_loop()
        query = query.strip()

        # Handle Spotify URLs by turning them into search terms
        if "spotify.com" in query:
            match = re.search(r"track/([a-zA-Z0-9]+)", query)
            if match:
                # Basic spotify track fallback query
                query = f"ytsearch:{query}"

        # If not URL, default to ytsearch
        if not query.startswith("http://") and not query.startswith("https://"):
            query = f"ytsearch:{query}"

        def _extract():
            # For playlists or single tracks
            is_playlist = "playlist" in query or "album" in query
            opts = dict(YTDL_OPTIONS)
            opts["noplaylist"] = not is_playlist
            with yt_dlp.YoutubeDL(opts) as ydl_inst:
                return ydl_inst.extract_info(query, download=False)

        info = await loop.run_in_executor(None, _extract)
        if not info:
            return []

        tracks = []
        if "entries" in info:
            entries = info["entries"]
            for entry in entries:
                if entry:
                    tracks.append(cls(entry, requester=requester))
        else:
            tracks.append(cls(info, requester=requester))

        return tracks
