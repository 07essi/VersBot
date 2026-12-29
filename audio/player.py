import asyncio
import random
import time
import discord
from audio.source import Track
from config import DEFAULT_VOLUME, AUTO_DISCONNECT_SECONDS
from ui.embeds import now_playing_embed
from ui.views import PlayerControlView
from party.client import BitChordPartyClient

class GuildPlayer:
    def __init__(self, bot, guild: discord.Guild):
        self.bot = bot
        self.guild = guild
        self.voice_client: discord.VoiceClient | None = None
        self.queue: list[Track] = []
        self.history: list[Track] = []
        self.current_track: Track | None = None
        
        self.volume: float = DEFAULT_VOLUME
        self.loop_mode: str = "off"  # "off", "track", "queue"
        self.is_paused: bool = False
        
        self.start_time: float = 0
        self.pause_start_time: float = 0
        self.total_paused_duration: float = 0
        
        self.party_client = BitChordPartyClient(player=self)
        self.now_playing_message: discord.Message | None = None
        self.text_channel: discord.TextChannel | None = None
        
        self._idle_task: asyncio.Task | None = None
        self._play_lock = asyncio.Lock()

    @property
    def voice_channel(self) -> discord.VoiceChannel | None:
        if self.voice_client and self.voice_client.channel:
            return self.voice_client.channel
        return None

    @property
    def position(self) -> float:
        if not self.current_track or self.start_time == 0:
            return 0.0
        if self.is_paused:
            return max(0.0, self.pause_start_time - self.start_time - self.total_paused_duration)
        return max(0.0, time.time() - self.start_time - self.total_paused_duration)

    def cycle_loop_mode(self) -> str:
        modes = ["off", "track", "queue"]
        idx = modes.index(self.loop_mode)
        self.loop_mode = modes[(idx + 1) % len(modes)]
        return self.loop_mode

    def shuffle(self):
        if self.queue:
            random.shuffle(self.queue)

    def pause(self):
        if self.voice_client and self.voice_client.is_playing() and not self.is_paused:
            self.voice_client.pause()
            self.is_paused = True
            self.pause_start_time = time.time()

    def resume(self):
        if self.voice_client and self.voice_client.is_paused() and self.is_paused:
            self.voice_client.resume()
            self.is_paused = False
            self.total_paused_duration += time.time() - self.pause_start_time

    def set_volume(self, vol: float):
        self.volume = max(0.0, min(2.0, vol))
        if self.voice_client and self.voice_client.source and isinstance(self.voice_client.source, discord.PCMVolumeTransformer):
            self.voice_client.source.volume = self.volume

    def skip(self):
        if self.voice_client and (self.voice_client.is_playing() or self.voice_client.is_paused()):
            self.voice_client.stop()

    async def previous(self) -> bool:
        if not self.history:
            return False
        prev_track = self.history.pop()
        if self.current_track:
            self.queue.insert(0, self.current_track)
        self.queue.insert(0, prev_track)
        self.skip()
        return True

    async def stop(self):
        self.queue.clear()
        self.history.clear()
        self.current_track = None
        if self.voice_client:
            if self.voice_client.is_playing() or self.voice_client.is_paused():
                self.voice_client.stop()
            await self.party_client.disconnect()

    def _reset_idle_timer(self):
        if self._idle_task and not self._idle_task.done():
            self._idle_task.cancel()

        async def _idle_check():
            await asyncio.sleep(AUTO_DISCONNECT_SECONDS)
            if self.voice_client and not self.voice_client.is_playing() and not self.queue:
                print(f"[Player] Idle timeout reached for guild {self.guild.id}. Disconnecting.")
                await self.voice_client.disconnect()
                self.voice_client = None

        self._idle_task = asyncio.create_task(_idle_check())

    async def add_tracks(self, tracks: list[Track], text_channel: discord.TextChannel | None = None):
        if text_channel:
            self.text_channel = text_channel

        self.queue.extend(tracks)
        if not self.voice_client or not self.voice_client.is_playing():
            await self.play_next()

    async def play_next(self):
        async with self._play_lock:
            if not self.voice_client or not self.voice_client.is_connected():
                return

            if self.loop_mode == "track" and self.current_track:
                # Replay current track
                track_to_play = self.current_track
            elif self.queue:
                if self.loop_mode == "queue" and self.current_track:
                    self.queue.append(self.current_track)

                if self.current_track:
                    self.history.append(self.current_track)
                    if len(self.history) > 20:
                        self.history.pop(0)

                track_to_play = self.queue.pop(0)
            else:
                self.current_track = None
                self._reset_idle_timer()
                return

            self.current_track = track_to_play
            self.start_time = time.time()
            self.total_paused_duration = 0
            self.is_paused = False

            try:
                source = await Track.create_source(track_to_play, volume=self.volume)
            except Exception as e:
                print(f"[Player Error] Failed to create audio source for {track_to_play.title}: {e}")
                if self.text_channel:
                    await self.text_channel.send(f"⚠️ Could not load audio for **{track_to_play.title}**. Skipping...")
                asyncio.create_task(self.play_next())
                return

            def after_playing(error):
                if error:
                    print(f"[Player Error] Playback error: {error}")
                fut = asyncio.run_coroutine_threadsafe(self.play_next(), self.bot.loop)
                try:
                    fut.result()
                except Exception as e:
                    print(f"[Player Error] Error in after_playing callback: {e}")

            self.voice_client.play(source, after=after_playing)

            # Send or update Now Playing embed
            if self.text_channel:
                embed = now_playing_embed(
                    track=track_to_play,
                    position_sec=0,
                    is_playing=True,
                    loop_mode=self.loop_mode,
                    volume=self.volume
                )
                view = PlayerControlView(player=self)
                try:
                    self.now_playing_message = await self.text_channel.send(embed=embed, view=view)
                except Exception as e:
                    print(f"[Player] Could not send now playing message: {e}")

    async def sync_from_party(self, query: str, is_playing: bool):
        """Synchronize with BitChord Listen Together Party Server."""
        if not self.voice_client or not self.voice_client.is_connected():
            return

        tracks = await Track.from_query(query)
        if tracks:
            new_track = tracks[0]
            if not self.current_track or self.current_track.title != new_track.title:
                self.queue.insert(0, new_track)
                self.skip()
        if not is_playing and not self.is_paused:
            self.pause()
        elif is_playing and self.is_paused:
            self.resume()
