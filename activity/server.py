import os
import json
import asyncio
import aiohttp
from aiohttp import web
import yt_dlp
import requests

from lyrics.lrclib import fetch_lyrics
from audio.source import YTDL_OPTIONS

class ActivityServer:
    def __init__(self, bot=None, host: str = "0.0.0.0", port: int = 3000):
        self.bot = bot
        self.host = host
        self.port = port
        self.app = web.Application()
        self.rooms: dict[str, dict] = {}  # room_id -> { "sockets": set(), "state": {...} }
        self.runner = None
        self._setup_routes()

    def _setup_routes(self):
        # API routes
        self.app.router.add_post("/api/token", self.handle_token)
        self.app.router.add_get("/api/search", self.handle_search)
        self.app.router.add_get("/api/stream", self.handle_stream)
        self.app.router.add_get("/api/lyrics", self.handle_lyrics)
        self.app.router.add_get("/api/status", self.handle_status)
        self.app.router.add_get("/ws", self.handle_websocket)

        # Serve static frontend
        static_dir = os.path.join(os.path.dirname(__file__), "static")
        self.app.router.add_static("/static", static_dir)
        self.app.router.add_get("/", self.handle_index)

    async def handle_index(self, request):
        index_file = os.path.join(os.path.dirname(__file__), "static", "index.html")
        return web.FileResponse(index_file)

    async def handle_status(self, request):
        return web.json_response({
            "status": "online",
            "name": "Vers Discord Activity Server",
            "bitChordCore": "v1.9.1",
            "activeRooms": len(self.rooms),
            "botConnected": self.bot is not None and self.bot.is_ready()
        })

    async def handle_token(self, request):
        """Exchange Discord OAuth2 authorization code for an access token."""
        try:
            data = await request.json()
            code = data.get("code")
            if not code:
                return web.json_response({"error": "Missing code"}, status=400)

            client_id = os.getenv("DISCORD_CLIENT_ID", "")
            client_secret = os.getenv("DISCORD_CLIENT_SECRET", "")

            if not client_id or not client_secret:
                return web.json_response({
                    "error": "Server not configured with DISCORD_CLIENT_ID or DISCORD_CLIENT_SECRET",
                    "mock": True,
                    "access_token": "mock_token"
                })

            async with aiohttp.ClientSession() as session:
                payload = {
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "grant_type": "authorization_code",
                    "code": code,
                }
                headers = {"Content-Type": "application/x-www-form-urlencoded"}
                async with session.post("https://discord.com/api/oauth2/token", data=payload, headers=headers) as resp:
                    resp_data = await resp.json()
                    return web.json_response(resp_data, status=resp.status)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_search(self, request):
        """Search YouTube / YouTube Music using yt-dlp."""
        query = request.query.get("q", "").strip()
        if not query:
            return web.json_response({"error": "Missing query parameter 'q'"}, status=400)

        loop = asyncio.get_running_loop()

        def _do_search():
            opts = dict(YTDL_OPTIONS)
            opts["extract_flat"] = True
            opts["noplaylist"] = True
            search_query = query if query.startswith("http") else f"ytsearch10:{query}"
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(search_query, download=False)
                if not info:
                    return []
                entries = info.get("entries", [info])
                results = []
                for e in entries:
                    if not e:
                        continue
                    results.append({
                        "id": e.get("id"),
                        "title": e.get("title", "Unknown"),
                        "artist": e.get("uploader") or e.get("artist") or "YouTube Music",
                        "duration": e.get("duration", 0),
                        "thumbnail": e.get("thumbnail") or f"https://i.ytimg.com/vi/{e.get('id')}/hqdefault.jpg",
                        "url": e.get("url") or f"https://www.youtube.com/watch?v={e.get('id')}"
                    })
                return results

        try:
            results = await loop.run_in_executor(None, _do_search)
            return web.json_response({"results": results})
        except Exception as e:
            return web.json_response({"error": str(e), "results": []}, status=500)

    async def handle_stream(self, request):
        """Resolve audio stream URL for playback in the web player."""
        video_id = request.query.get("id", "").strip()
        url = request.query.get("url", "").strip()

        target = url or (f"https://www.youtube.com/watch?v={video_id}" if video_id else "")
        if not target:
            return web.json_response({"error": "Missing id or url parameter"}, status=400)

        loop = asyncio.get_running_loop()

        def _resolve():
            opts = dict(YTDL_OPTIONS)
            opts["extract_flat"] = False
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(target, download=False)
                return {
                    "streamUrl": info.get("url"),
                    "title": info.get("title"),
                    "artist": info.get("uploader") or info.get("artist"),
                    "duration": info.get("duration", 0),
                    "thumbnail": info.get("thumbnail")
                }

        try:
            data = await loop.run_in_executor(None, _resolve)
            return web.json_response(data)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_lyrics(self, request):
        """Fetch lyrics from LRCLIB."""
        track = request.query.get("track", "")
        artist = request.query.get("artist", "")
        duration = int(request.query.get("duration", "0"))

        loop = asyncio.get_running_loop()
        res = await loop.run_in_executor(None, lambda: fetch_lyrics(track, artist, duration))
        if res:
            return web.json_response({
                "trackName": res.track_name,
                "artistName": res.artist_name,
                "plainLyrics": res.plain_lyrics,
                "syncedLyrics": res.synced_lyrics,
                "instrumental": res.instrumental
            })
        return web.json_response({"error": "Lyrics not found"}, status=404)

    async def handle_websocket(self, request):
        """WebSocket endpoint for real-time multiplayer music room sync."""
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        room_id = request.query.get("room", "global")
        if room_id not in self.rooms:
            self.rooms[room_id] = {
                "sockets": set(),
                "state": {
                    "currentTrack": None,
                    "isPlaying": False,
                    "position": 0,
                    "queue": [],
                    "lastUpdate": asyncio.get_event_loop().time()
                }
            }

        room = self.rooms[room_id]
        room["sockets"].add(ws)

        # Send initial room state
        await ws.send_json({
            "type": "state",
            "state": room["state"]
        })

        try:
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                        action = data.get("type")

                        if action == "play":
                            room["state"]["isPlaying"] = True
                            if "track" in data:
                                room["state"]["currentTrack"] = data["track"]
                            if "position" in data:
                                room["state"]["position"] = data["position"]
                            room["state"]["lastUpdate"] = asyncio.get_event_loop().time()
                            await self._broadcast(room, {"type": "state", "state": room["state"]})

                        elif action == "pause":
                            room["state"]["isPlaying"] = False
                            if "position" in data:
                                room["state"]["position"] = data["position"]
                            room["state"]["lastUpdate"] = asyncio.get_event_loop().time()
                            await self._broadcast(room, {"type": "state", "state": room["state"]})

                        elif action == "seek":
                            room["state"]["position"] = data.get("position", 0)
                            room["state"]["lastUpdate"] = asyncio.get_event_loop().time()
                            await self._broadcast(room, {"type": "state", "state": room["state"]})

                        elif action == "queue_add":
                            track = data.get("track")
                            if track:
                                room["state"]["queue"].append(track)
                                await self._broadcast(room, {"type": "queue", "queue": room["state"]["queue"]})

                        elif action == "queue_remove":
                            idx = data.get("index")
                            if idx is not None and 0 <= idx < len(room["state"]["queue"]):
                                room["state"]["queue"].pop(idx)
                                await self._broadcast(room, {"type": "queue", "queue": room["state"]["queue"]})

                        elif action == "sync":
                            await ws.send_json({"type": "state", "state": room["state"]})

                    except Exception as e:
                        print(f"[WS Room Error] {e}")

                elif msg.type == aiohttp.WSMsgType.ERROR:
                    print(f"[WS Error] {ws.exception()}")
        finally:
            room["sockets"].discard(ws)
            if not room["sockets"]:
                # Keep state temporarily
                pass

        return ws

    async def _broadcast(self, room: dict, payload: dict):
        message = json.dumps(payload)
        for s in list(room["sockets"]):
            if not s.closed:
                try:
                    await s.send_str(message)
                except Exception:
                    pass

    async def start(self):
        """Start aiohttp server in background."""
        self.runner = web.AppRunner(self.app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, self.host, self.port)
        await site.start()
        print(f"==================================================")
        print(f"  Vers Discord Activity Server running on http://{self.host}:{self.port}")
        print(f"  Open in browser: http://localhost:{self.port}")
        print(f"==================================================")

    async def stop(self):
        if self.runner:
            await self.runner.cleanup()
