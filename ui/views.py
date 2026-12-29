import discord
from lyrics.lrclib import fetch_lyrics
from ui.embeds import lyrics_embed, queue_embed, EMBED_COLOR
from config import ACTIVITY_URL

class TrackSelectDropdown(discord.ui.Select):
    def __init__(self, tracks: list, player):
        self.tracks = tracks
        self.player = player

        options = []
        for idx, t in enumerate(tracks[:10]):
            title = t.title[:80]
            artist = t.uploader[:50]
            desc = f"{artist} • {t.duration_formatted}"[:100]
            options.append(
                discord.SelectOption(
                    label=f"{idx + 1}. {title}",
                    description=desc,
                    value=str(idx),
                    emoji="🎵"
                )
            )

        super().__init__(
            placeholder="Select a track to play or add to queue...",
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        idx = int(self.values[0])
        chosen_track = self.tracks[idx]
        chosen_track.requester = interaction.user

        await self.player.add_tracks([chosen_track], text_channel=interaction.channel)

        embed = discord.Embed(
            title="🎵 Queued Selected Track",
            description=f"**[{chosen_track.title}]({chosen_track.webpage_url})**\nArtist: `{chosen_track.uploader}` • Duration: `{chosen_track.duration_formatted}`",
            color=EMBED_COLOR
        )
        if chosen_track.thumbnail:
            embed.set_thumbnail(url=chosen_track.thumbnail)

        await interaction.response.edit_message(content=None, embed=embed, view=None)

class TrackSelectView(discord.ui.View):
    def __init__(self, tracks: list, player):
        super().__init__(timeout=60)
        self.add_item(TrackSelectDropdown(tracks, player))

class PlayerControlView(discord.ui.View):
    def __init__(self, player, activity_url: str = ACTIVITY_URL):
        super().__init__(timeout=None)
        self.player = player
        self.activity_url = activity_url

        # Add Activity Link Button if available
        if self.activity_url:
            self.add_item(discord.ui.Button(
                label="Open In-App Activity",
                emoji="🚀",
                style=discord.ButtonStyle.link,
                url=self.activity_url
            ))

    @discord.ui.button(label="", emoji="⏮️", style=discord.ButtonStyle.secondary, custom_id="btn_prev", row=0)
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to the same voice channel to use controls.", ephemeral=True)
            return

        success = await self.player.previous()
        if success:
            await interaction.response.send_message("⏮️ Returning to previous track...", ephemeral=True)
        else:
            await interaction.response.send_message("No previous track in history.", ephemeral=True)

    @discord.ui.button(label="", emoji="⏯️", style=discord.ButtonStyle.primary, custom_id="btn_playpause", row=0)
    async def playpause_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to the same voice channel to use controls.", ephemeral=True)
            return

        if self.player.is_paused:
            self.player.resume()
            await interaction.response.send_message("▶️ Resumed playback.", ephemeral=True)
        else:
            self.player.pause()
            await interaction.response.send_message("⏸️ Paused playback.", ephemeral=True)

    @discord.ui.button(label="", emoji="⏭️", style=discord.ButtonStyle.secondary, custom_id="btn_skip", row=0)
    async def skip_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to the same voice channel to use controls.", ephemeral=True)
            return

        self.player.skip()
        await interaction.response.send_message("⏭️ Skipped current track.", ephemeral=True)

    @discord.ui.button(label="", emoji="🔀", style=discord.ButtonStyle.secondary, custom_id="btn_shuffle", row=0)
    async def shuffle_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to the same voice channel to use controls.", ephemeral=True)
            return

        self.player.shuffle()
        await interaction.response.send_message("🔀 Shuffled the queue.", ephemeral=True)

    @discord.ui.button(label="", emoji="🔁", style=discord.ButtonStyle.secondary, custom_id="btn_loop", row=0)
    async def loop_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to the same voice channel to use controls.", ephemeral=True)
            return

        mode = self.player.cycle_loop_mode()
        await interaction.response.send_message(f"🔁 Loop mode set to: **{mode.upper()}**", ephemeral=True)

    @discord.ui.button(label="Lyrics", emoji="📜", style=discord.ButtonStyle.secondary, custom_id="btn_lyrics", row=1)
    async def lyrics_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        current = self.player.current_track
        if not current:
            await interaction.response.send_message("Nothing is currently playing.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        lyrics_res = fetch_lyrics(current.title, current.uploader, int(current.duration))
        embed = lyrics_embed(current.title, current.uploader, lyrics_res)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Queue", emoji="📑", style=discord.ButtonStyle.secondary, custom_id="btn_queue", row=1)
    async def queue_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = queue_embed(self.player.queue, self.player.current_track, page=1)
        view = QueuePaginationView(self.player, page=1)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @discord.ui.button(label="Stop", emoji="⏹️", style=discord.ButtonStyle.danger, custom_id="btn_stop", row=1)
    async def stop_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to the same voice channel to use controls.", ephemeral=True)
            return

        await self.player.stop()
        await interaction.response.send_message("⏹️ Playback stopped and queue cleared.", ephemeral=True)

class QueuePaginationView(discord.ui.View):
    def __init__(self, player, page: int = 1, per_page: int = 8):
        super().__init__(timeout=60)
        self.player = player
        self.page = page
        self.per_page = per_page
        self.total_pages = max(1, (len(player.queue) + per_page - 1) // per_page)
        self._update_buttons()

    def _update_buttons(self):
        self.btn_prev_page.disabled = (self.page <= 1)
        self.btn_next_page.disabled = (self.page >= self.total_pages)

    @discord.ui.button(label="Previous Page", emoji="⬅️", style=discord.ButtonStyle.secondary)
    async def btn_prev_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = max(1, self.page - 1)
        self._update_buttons()
        embed = queue_embed(self.player.queue, self.player.current_track, page=self.page, per_page=self.per_page)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Next Page", emoji="➡️", style=discord.ButtonStyle.secondary)
    async def btn_next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = min(self.total_pages, self.page + 1)
        self._update_buttons()
        embed = queue_embed(self.player.queue, self.player.current_track, page=self.page, per_page=self.per_page)
        await interaction.response.edit_message(embed=embed, view=self)

class ControlDashboardView(discord.ui.View):
    """Full interactive dashboard view for /panel."""
    def __init__(self, player, activity_url: str = ACTIVITY_URL):
        super().__init__(timeout=None)
        self.player = player
        self.activity_url = activity_url

        if self.activity_url:
            self.add_item(discord.ui.Button(
                label="🚀 In-App Activity",
                style=discord.ButtonStyle.link,
                url=self.activity_url,
                row=2
            ))

    @discord.ui.button(label="Prev", emoji="⏮️", style=discord.ButtonStyle.secondary, row=0)
    async def prev(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to the same voice channel.", ephemeral=True)
            return
        await self.player.previous()
        await interaction.response.send_message("⏮️ Previous track", ephemeral=True)

    @discord.ui.button(label="Play/Pause", emoji="⏯️", style=discord.ButtonStyle.primary, row=0)
    async def playpause(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to the same voice channel.", ephemeral=True)
            return
        if self.player.is_paused:
            self.player.resume()
            await interaction.response.send_message("▶️ Play", ephemeral=True)
        else:
            self.player.pause()
            await interaction.response.send_message("⏸️ Pause", ephemeral=True)

    @discord.ui.button(label="Skip", emoji="⏭️", style=discord.ButtonStyle.secondary, row=0)
    async def skip(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to the same voice channel.", ephemeral=True)
            return
        self.player.skip()
        await interaction.response.send_message("⏭️ Skipped", ephemeral=True)

    @discord.ui.button(label="Vol -10%", emoji="🔉", style=discord.ButtonStyle.secondary, row=1)
    async def vol_down(self, interaction: discord.Interaction, button: discord.ui.Button):
        new_vol = max(0.0, self.player.volume - 0.1)
        self.player.set_volume(new_vol)
        await interaction.response.send_message(f"🔉 Volume: **{int(new_vol * 100)}%**", ephemeral=True)

    @discord.ui.button(label="Vol +10%", emoji="🔊", style=discord.ButtonStyle.secondary, row=1)
    async def vol_up(self, interaction: discord.Interaction, button: discord.ui.Button):
        new_vol = min(2.0, self.player.volume + 0.1)
        self.player.set_volume(new_vol)
        await interaction.response.send_message(f"🔊 Volume: **{int(new_vol * 100)}%**", ephemeral=True)

    @discord.ui.button(label="Lyrics", emoji="📜", style=discord.ButtonStyle.secondary, row=1)
    async def lyrics(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.player.current_track:
            await interaction.response.send_message("No track playing.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        t = self.player.current_track
        res = fetch_lyrics(t.title, t.uploader, int(t.duration))
        embed = lyrics_embed(t.title, t.uploader, res)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Stop", emoji="⏹️", style=discord.ButtonStyle.danger, row=1)
    async def stop(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.voice or interaction.user.voice.channel != self.player.voice_channel:
            await interaction.response.send_message("❌ Connect to voice.", ephemeral=True)
            return
        await self.player.stop()
        await interaction.response.send_message("⏹️ Playback stopped.", ephemeral=True)
