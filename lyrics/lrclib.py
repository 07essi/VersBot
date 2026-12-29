import urllib.parse
import requests

LRCLIB_BASE_URL = "https://lrclib.net/api"
USER_AGENT = "VersBot/1.0 (BitChord Discord Edition; +https://github.com/kushagrasinghx/BitChord)"

class LyricsResult:
    def __init__(self, track_name: str, artist_name: str, plain_lyrics: str = None, synced_lyrics: str = None, instrumental: bool = False):
        self.track_name = track_name
        self.artist_name = artist_name
        self.plain_lyrics = plain_lyrics or ""
        self.synced_lyrics = synced_lyrics or ""
        self.instrumental = instrumental

    @property
    def has_lyrics(self) -> bool:
        return bool(self.plain_lyrics or self.synced_lyrics)

def fetch_lyrics(track_name: str, artist_name: str = "", duration_seconds: int = 0) -> LyricsResult | None:
    """Fetch lyrics from LRCLIB using exact match or search."""
    headers = {"User-Agent": USER_AGENT}
    
    # 1. Try exact get if artist provided
    if artist_name:
        params = {
            "track_name": track_name,
            "artist_name": artist_name,
        }
        if duration_seconds > 0:
            params["duration"] = duration_seconds
            
        try:
            resp = requests.get(f"{LRCLIB_BASE_URL}/get", params=params, headers=headers, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                return LyricsResult(
                    track_name=data.get("trackName", track_name),
                    artist_name=data.get("artistName", artist_name),
                    plain_lyrics=data.get("plainLyrics"),
                    synced_lyrics=data.get("syncedLyrics"),
                    instrumental=data.get("instrumental", False)
                )
        except Exception:
            pass

    # 2. Try search query fallback
    query = f"{track_name} {artist_name}".strip()
    try:
        resp = requests.get(f"{LRCLIB_BASE_URL}/search", params={"q": query}, headers=headers, timeout=5)
        if resp.status_code == 200:
            results = resp.json()
            if results and isinstance(results, list):
                best = results[0]
                return LyricsResult(
                    track_name=best.get("trackName", track_name),
                    artist_name=best.get("artistName", artist_name),
                    plain_lyrics=best.get("plainLyrics"),
                    synced_lyrics=best.get("syncedLyrics"),
                    instrumental=best.get("instrumental", False)
                )
    except Exception:
        pass

    return None
