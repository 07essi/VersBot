import asyncio
import json
import time
import requests
import websockets
from config import BITCHORD_SERVER_URL

class BitChordPartyClient:
    """Client for BitChord / Vers Listen Together Party Server."""
    def __init__(self, base_url: str = BITCHORD_SERVER_URL, player=None):
        self.base_url = base_url.rstrip("/")
        self.player = player
        self.code: str | None = None
        self.token: str | None = None
        self.ws = None
        self._task: asyncio.Task | None = None
        self.is_connected = False
        self.party_data: dict = {}

    async def create_party(self, display_name: str = "Vers Discord Bot") -> dict | None:
        """Create a new BitChord listen together party session."""
        loop = asyncio.get_running_loop()
        url = f"{self.base_url}/api/parties"
        payload = {
            "userId": "vers-discord-bot",
            "deviceId": "discord-vc-gateway",
            "displayName": display_name,
            "avatarUrl": "https://raw.githubusercontent.com/kushagrasinghx/BitChord/main/Logo.png"
        }
        
        def _post():
            return requests.post(url, json=payload, timeout=8)

        res = await loop.run_in_executor(None, _post)
        if res.status_code in (200, 201):
            data = res.json()
            self.code = data["code"]
            self.token = data["token"]
            self.party_data = data.get("party", {})
            return data
        return None

    async def join_party(self, code: str, display_name: str = "Vers Discord Bot") -> dict | None:
        """Join an existing BitChord party by code."""
        loop = asyncio.get_running_loop()
        clean_code = code.strip().upper()
        url = f"{self.base_url}/api/parties/{clean_code}/join"
        payload = {
            "userId": "vers-discord-bot",
            "deviceId": "discord-vc-gateway",
            "displayName": display_name,
            "avatarUrl": "https://raw.githubusercontent.com/kushagrasinghx/BitChord/main/Logo.png"
        }

        def _post():
            return requests.post(url, json=payload, timeout=8)

        res = await loop.run_in_executor(None, _post)
        if res.status_code in (200, 201):
            data = res.json()
            self.code = clean_code
            self.token = data["token"]
            self.party_data = data.get("party", {})
            return data
        return None

    async def connect_websocket(self):
        """Connect to the WebSocket and listen for synced playback events."""
        if not self.code or not self.token:
            return

        ws_url = self.base_url.replace("https://", "wss://").replace("http://", "ws://")
        endpoint = f"{ws_url}/ws/parties/{self.code}"
        subprotocols = ["bitchord.v1", f"bitchord.token.{self.token}"]

        try:
            async with websockets.connect(
                endpoint,
                subprotocols=subprotocols,
                extra_headers={"Authorization": f"Bearer {self.token}"}
            ) as ws:
                self.ws = ws
                self.is_connected = True
                print(f"[BitChord Party] Connected to WebSocket for party {self.code}")

                # Send initial sync
                await ws.send(json.dumps({"type": "sync"}))

                async for raw_msg in ws:
                    try:
                        msg = json.loads(raw_msg)
                        msg_type = msg.get("type")
                        
                        if msg_type == "state":
                            self.party_data = msg
                            track_info = msg.get("track")
                            is_playing = msg.get("isPlaying", False)
                            
                            # If party changes track, notify local player
                            if track_info and self.player:
                                video_id = track_info.get("videoId")
                                title = track_info.get("title", "")
                                artist = track_info.get("artist", "")
                                query = f"https://www.youtube.com/watch?v={video_id}" if video_id else f"{title} {artist}"
                                asyncio.create_task(self.player.sync_from_party(query, is_playing))
                                
                        elif msg_type == "ping":
                            # Reply with pong
                            await ws.send(json.dumps({
                                "type": "pong",
                                "clientMs": msg.get("clientMs", int(time.time() * 1000)),
                                "serverMs": int(time.time() * 1000)
                            }))
                    except Exception as e:
                        print(f"[BitChord Party] Error processing message: {e}")

        except Exception as e:
            print(f"[BitChord Party] WebSocket disconnected: {e}")
        finally:
            self.is_connected = False
            self.ws = None

    def start_sync(self):
        """Start background WebSocket listener."""
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = asyncio.create_task(self.connect_websocket())

    async def disconnect(self):
        """Disconnect and leave room."""
        if self._task and not self._task.done():
            self._task.cancel()
        if self.ws:
            await self.ws.close()
        self.is_connected = False
        self.code = None
        self.token = None
