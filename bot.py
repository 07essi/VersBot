import os
import sys
import asyncio
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from config import (
    DISCORD_BOT_TOKEN,
    DISCORD_CLIENT_ID,
    COMMAND_PREFIX,
    ACTIVITY_HOST,
    ACTIVITY_PORT,
    ACTIVITY_URL,
    EMBED_COLOR,
    EMBED_ACCENT
)
from audio.player import GuildPlayer
from audio.source import Track
from ui.embeds import (
    now_playing_embed,
    queue_embed,
    lyrics_embed,
    party_embed
)
from ui.views import (
    PlayerControlView,
    TrackSelectView,
    QueuePaginationView,
    ControlDashboardView
)
from lyrics.lrclib import fetch_lyrics
from activity.server import ActivityServer

intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
intents.guilds = True

bot = commands.Bot(command_prefix=COMMAND_PREFIX, intents=intents)
players: dict[int, GuildPlayer] = {}
activity_server = ActivityServer(bot=bot, host=ACTIVITY_HOST, port=ACTIVITY_PORT)

def get_player(guild: discord.Guild) -> GuildPlayer:
    if guild.id not in players:
        players[guild.id] = GuildPlayer(bot, guild)
    return players[guild.id]

async def ensure_voice(interaction: discord.Interaction) -> discord.VoiceClient | None:
    """Ensure user and bot are in voice channel."""
    if not interaction.user.voice or not interaction.user.voice.channel:
        await interaction.response.send_message("❌ You must be connected to a voice channel to use this command.", ephemeral=True)
        return None

    user_channel = interaction.user.voice.channel
    voice_client = interaction.guild.voice_client

    if not voice_client:
        voice_client = await user_channel.connect()
    elif voice_client.channel != user_channel:
        await voice_client.move_to(user_channel)

    player = get_player(interaction.guild)
    player.voice_client = voice_client
    return voice_client

@bot.event
async def on_ready():
    print(f"==================================================")
    print(f"  Vers Discord Bot & Activity Server is ONLINE!")
    print(f"  Logged in as: {bot.user.name}#{bot.user.discriminator} (ID: {bot.user.id})")
    print(f"  Connected to {len(bot.guilds)} server(s)")
    print(f"  Activity URL: {ACTIVITY_URL}")
    print(f"==================================================")

    activity = discord.Activity(
        type=discord.ActivityType.listening,
        name="Vers • /activity • /play"
    )
    await bot.change_presence(status=discord.Status.online, activity=activity)

    try:
        synced = await bot.tree.sync()
        print(f"[Vers Bot] Synced {len(synced)} application slash commands.")
    except Exception as e:
        print(f"[Vers Bot] Failed to sync application slash commands: {e}")

@bot.tree.command(name="activity", description="Launch the Vers interactive In-App Music Activity inside Discord")
async def cmd_activity(interaction: discord.Interaction):
    """Generates an embedded Discord Activity invite for the current voice channel."""
    if not interaction.user.voice or not interaction.user.voice.channel:
        await interaction.response.send_message("❌ Connect to a voice channel first to launch the Vers Activity.", ephemeral=True)
        return

    channel = interaction.user.voice.channel
    app_id = DISCORD_CLIENT_ID or str(bot.user.id)

    invite_url = None
    try:
        # Request Discord Activity Invite
        async with aiohttp.ClientSession() as session:
            headers = {
                "Authorization": f"Bot {DISCORD_BOT_TOKEN}",
                "Content-Type": "application/json"
            }
            payload = {
                "max_age": 86400,
                "max_uses": 0,
                "target_type": 2,  # Embedded Application
                "target_application_id": app_id
            }
            async with session.post(f"https://discord.com/api/v10/channels/{channel.id}/invites", json=payload, headers=headers) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    invite_code = data.get("code")
                    if invite_code:
                        invite_url = f"https://discord.gg/{invite_code}"
    except Exception as e:
        print(f"[Activity Invite Error] {e}")

    embed = discord.Embed(
        title="🚀 Launch Vers — In-App Discord Activity",
        description=(
            f"Click below to launch the **Vers Apple Music-style player** directly inside **{channel.name}**!\n\n"
            "• **Interactive In-App UI**: Frosted glass design, real-time synchronized lyrics, live search.\n"
            "• **Multiplayer Sync**: Everyone in the voice channel sees & hears music synchronized together.\n"
            "• **BitChord Core**: High quality streaming & queue management."
        ),
        color=EMBED_COLOR
    )
    embed.set_thumbnail(url="https://raw.githubusercontent.com/kushagrasinghx/BitChord/main/Logo.png")
    embed.set_footer(text="Discord Embedded App SDK • BitChord Web Core")

    view = discord.ui.View()
    if invite_url:
        view.add_item(discord.ui.Button(
            label="Join Activity In Discord",
            emoji="🚀",
            style=discord.ButtonStyle.link,
            url=invite_url
        ))

    view.add_item(discord.ui.Button(
        label="Open Web Player",
        emoji="🌐",
        style=discord.ButtonStyle.link,
        url=ACTIVITY_URL
    ))

    await interaction.response.send_message(embed=embed, view=view)

@bot.tree.command(name="panel", description="Open the persistent interactive music control dashboard")
async def cmd_panel(interaction: discord.Interaction):
    player = get_player(interaction.guild)
    embed = discord.Embed(
        title="🎛️ Vers Interactive Control Dashboard",
        description="Manage your music stream, adjust volume, view lyrics, or launch the in-app Activity.",
        color=EMBED_COLOR
    )
    curr = player.current_track
    if curr:
        embed.add_field(name="Now Playing", value=f"🎵 **[{curr.title}]({curr.webpage_url})**\nArtist: `{curr.uploader}` • Duration: `{curr.duration_formatted}`", inline=False)
    else:
        embed.add_field(name="Status", value="*No track currently playing. Use `/play` or `/search`.*", inline=False)

    view = ControlDashboardView(player=player, activity_url=ACTIVITY_URL)
    await interaction.response.send_message(embed=embed, view=view)

@bot.tree.command(name="search", description="Search YouTube Music with an interactive dropdown selection menu")
@app_commands.describe(query="Song title or artist to search")
async def cmd_search(interaction: discord.Interaction, query: str):
    await interaction.response.defer()
    voice_client = await ensure_voice(interaction)
    if not voice_client:
        return

    player = get_player(interaction.guild)
    try:
        tracks = await Track.from_query(query, requester=interaction.user)
    except Exception as e:
        await interaction.followup.send(f"❌ Error searching: `{e}`")
        return

    if not tracks:
        await interaction.followup.send(f"❌ No tracks found for: `{query}`")
        return

    embed = discord.Embed(
        title=f"🔍 Search Results for: {query}",
        description="Select a song from the dropdown menu below to play or add it to the queue:",
        color=EMBED_COLOR
    )
    view = TrackSelectView(tracks=tracks, player=player)
    await interaction.followup.send(embed=embed, view=view)

@bot.tree.command(name="play", description="Play audio from YouTube Music, YouTube, or Spotify search")
@app_commands.describe(query="Song title, artist, or YouTube URL")
async def cmd_play(interaction: discord.Interaction, query: str):
    await interaction.response.defer()
    voice_client = await ensure_voice(interaction)
    if not voice_client:
        return

    player = get_player(interaction.guild)
    try:
        tracks = await Track.from_query(query, requester=interaction.user)
    except Exception as e:
        await interaction.followup.send(f"❌ Failed to find or load track: `{e}`")
        return

    if not tracks:
        await interaction.followup.send(f"❌ No matching tracks found for: `{query}`")
        return

    first_track = tracks[0]
    await player.add_tracks(tracks, text_channel=interaction.channel)

    if len(tracks) > 1:
        embed = discord.Embed(
            title="🎶 Playlist Queued",
            description=f"Added **{len(tracks)}** tracks to the Vers queue.\nFirst up: **[{first_track.title}]({first_track.webpage_url})**",
            color=EMBED_COLOR
        )
        if first_track.thumbnail:
            embed.set_thumbnail(url=first_track.thumbnail)
        await interaction.followup.send(embed=embed)
    else:
        if player.voice_client.is_playing() and player.current_track != first_track:
            embed = discord.Embed(
                title="➕ Track Added to Queue",
                description=f"**[{first_track.title}]({first_track.webpage_url})**\nDuration: `{first_track.duration_formatted}` • Position: `#{len(player.queue)}`",
                color=EMBED_COLOR
            )
            if first_track.thumbnail:
                embed.set_thumbnail(url=first_track.thumbnail)
            await interaction.followup.send(embed=embed)
        else:
            await interaction.followup.send(f"🎵 Now playing **{first_track.title}**!")

@bot.tree.command(name="pause", description="Pause current music playback")
async def cmd_pause(interaction: discord.Interaction):
    player = get_player(interaction.guild)
    if not player.voice_client or not player.voice_client.is_playing():
        await interaction.response.send_message("❌ Nothing is currently playing.", ephemeral=True)
        return
    player.pause()
    await interaction.response.send_message("⏸️ Paused playback.")

@bot.tree.command(name="resume", description="Resume paused music playback")
async def cmd_resume(interaction: discord.Interaction):
    player = get_player(interaction.guild)
    if not player.voice_client or not player.is_paused:
        await interaction.response.send_message("❌ Music is not currently paused.", ephemeral=True)
        return
    player.resume()
    await interaction.response.send_message("▶️ Resumed playback.")

@bot.tree.command(name="skip", description="Skip to the next song in the queue")
async def cmd_skip(interaction: discord.Interaction):
    player = get_player(interaction.guild)
    if not player.voice_client or not (player.voice_client.is_playing() or player.voice_client.is_paused()):
        await interaction.response.send_message("❌ Nothing is currently playing.", ephemeral=True)
        return
    player.skip()
    await interaction.response.send_message("⏭️ Skipped current track.")

@bot.tree.command(name="prev", description="Play previous track from history")
async def cmd_prev(interaction: discord.Interaction):
    player = get_player(interaction.guild)
    success = await player.previous()
    if success:
        await interaction.response.send_message("⏮️ Going back to previous track...")
    else:
        await interaction.response.send_message("❌ No previous track in history.", ephemeral=True)

@bot.tree.command(name="stop", description="Stop playback, clear queue, and leave voice channel")
async def cmd_stop(interaction: discord.Interaction):
    player = get_player(interaction.guild)
    await player.stop()
    if player.voice_client:
        await player.voice_client.disconnect()
        player.voice_client = None
    await interaction.response.send_message("⏹️ Playback stopped, queue cleared, and disconnected from voice.")

@bot.tree.command(name="queue", description="Display current tracks in the queue with interactive pagination")
@app_commands.describe(page="Page number")
async def cmd_queue(interaction: discord.Interaction, page: int = 1):
    player = get_player(interaction.guild)
    embed = queue_embed(player.queue, player.current_track, page=page)
    view = QueuePaginationView(player, page=page)
    await interaction.response.send_message(embed=embed, view=view)

@bot.tree.command(name="nowplaying", description="View current song with live controls and Activity button")
async def cmd_nowplaying(interaction: discord.Interaction):
    player = get_player(interaction.guild)
    if not player.current_track:
        await interaction.response.send_message("❌ Nothing is currently playing.", ephemeral=True)
        return

    embed = now_playing_embed(
        track=player.current_track,
        position_sec=player.position,
        is_playing=not player.is_paused,
        loop_mode=player.loop_mode,
        volume=player.volume
    )
    view = PlayerControlView(player=player, activity_url=ACTIVITY_URL)
    await interaction.response.send_message(embed=embed, view=view)

@bot.tree.command(name="lyrics", description="Fetch synced/plain lyrics from LRCLIB")
@app_commands.describe(query="Optional song title and artist (defaults to currently playing track)")
async def cmd_lyrics(interaction: discord.Interaction, query: str | None = None):
    await interaction.response.defer()
    player = get_player(interaction.guild)

    if query:
        lyrics_res = fetch_lyrics(track_name=query)
        embed = lyrics_embed(query, "Search Result", lyrics_res)
    else:
        if not player.current_track:
            await interaction.followup.send("❌ Nothing is currently playing. Provide a song name like `/lyrics Bohemian Rhapsody`.", ephemeral=True)
            return
        t = player.current_track
        lyrics_res = fetch_lyrics(t.title, t.uploader, int(t.duration))
        embed = lyrics_embed(t.title, t.uploader, lyrics_res)

    await interaction.followup.send(embed=embed)

@bot.tree.command(name="volume", description="Adjust playback volume (1-100%)")
@app_commands.describe(level="Volume percentage from 1 to 100")
async def cmd_volume(interaction: discord.Interaction, level: int):
    player = get_player(interaction.guild)
    vol = max(1, min(100, level)) / 100.0
    player.set_volume(vol)
    await interaction.response.send_message(f"🔊 Volume set to **{level}%**.")

@bot.tree.command(name="shuffle", description="Shuffle the tracks currently in the queue")
async def cmd_shuffle(interaction: discord.Interaction):
    player = get_player(interaction.guild)
    if not player.queue:
        await interaction.response.send_message("❌ The queue is empty.", ephemeral=True)
        return
    player.shuffle()
    await interaction.response.send_message(f"🔀 Shuffled **{len(player.queue)}** tracks in queue.")

@bot.tree.command(name="loop", description="Toggle or set loop mode")
@app_commands.describe(mode="Choose loop mode")
@app_commands.choices(mode=[
    app_commands.Choice(name="Off (No repeat)", value="off"),
    app_commands.Choice(name="Track (Repeat current song)", value="track"),
    app_commands.Choice(name="Queue (Repeat entire queue)", value="queue")
])
async def cmd_loop(interaction: discord.Interaction, mode: str):
    player = get_player(interaction.guild)
    player.loop_mode = mode
    await interaction.response.send_message(f"🔁 Loop mode set to: **{mode.upper()}**.")

@bot.tree.command(name="party_create", description="Create a new BitChord 'Listen Together' synced room")
async def cmd_party_create(interaction: discord.Interaction):
    await interaction.response.defer()
    voice_client = await ensure_voice(interaction)
    if not voice_client:
        return

    player = get_player(interaction.guild)
    data = await player.party_client.create_party(display_name=f"Discord ({interaction.guild.name})")
    if not data:
        await interaction.followup.send("❌ Could not connect to BitChord party server.")
        return

    code = data["code"]
    player.party_client.start_sync()
    embed = party_embed(code=code, party_data=data.get("party", {}), is_connected=True)
    await interaction.followup.send(embed=embed)

@bot.tree.command(name="party_join", description="Join an existing BitChord / Vers Listen Together room by code")
@app_commands.describe(code="6-character room code")
async def cmd_party_join(interaction: discord.Interaction, code: str):
    await interaction.response.defer()
    voice_client = await ensure_voice(interaction)
    if not voice_client:
        return

    player = get_player(interaction.guild)
    data = await player.party_client.join_party(code=code, display_name=f"Discord ({interaction.guild.name})")
    if not data:
        await interaction.followup.send(f"❌ Failed to join room `{code}`. Please check the code.")
        return

    player.party_client.start_sync()
    embed = party_embed(code=code, party_data=data.get("party", {}), is_connected=True)
    await interaction.followup.send(embed=embed)

@bot.tree.command(name="party_leave", description="Leave the active BitChord Listen Together room")
async def cmd_party_leave(interaction: discord.Interaction):
    player = get_player(interaction.guild)
    if not player.party_client.is_connected and not player.party_client.code:
        await interaction.response.send_message("❌ Bot is not currently in a party room.", ephemeral=True)
        return

    code = player.party_client.code
    await player.party_client.disconnect()
    await interaction.response.send_message(f"👋 Left BitChord party room `{code}`.")

# ==========================================
# Traditional Prefix Commands (!play, !p, !skip, etc.)
# ==========================================

async def ensure_voice_ctx(ctx: commands.Context) -> discord.VoiceClient | None:
    if not ctx.author.voice or not ctx.author.voice.channel:
        await ctx.send("❌ You must be connected to a voice channel to use this command.")
        return None
    user_channel = ctx.author.voice.channel
    voice_client = ctx.guild.voice_client
    if not voice_client:
        voice_client = await user_channel.connect()
    elif voice_client.channel != user_channel:
        await voice_client.move_to(user_channel)
    return voice_client

@bot.command(name="play", aliases=["p"])
async def p_play(ctx: commands.Context, *, query: str):
    voice_client = await ensure_voice_ctx(ctx)
    if not voice_client:
        return
    player = get_player(ctx.guild)
    player.text_channel = ctx.channel
    async with ctx.typing():
        track = await Track.from_query(query, requester=ctx.author)
        if not track:
            await ctx.send(f"❌ No results found for `{query}`.")
            return
        await player.add_track(track)
        if player.is_playing:
            embed = discord.Embed(
                title="🎵 Added to Queue",
                description=f"**[{track.title}]({track.webpage_url})**\nDuration: `{track.duration_formatted}`",
                color=EMBED_COLOR
            )
            if track.thumbnail:
                embed.set_thumbnail(url=track.thumbnail)
            await ctx.send(embed=embed)

@bot.command(name="skip", aliases=["s", "next"])
async def p_skip(ctx: commands.Context):
    player = get_player(ctx.guild)
    if not player.is_playing:
        await ctx.send("❌ Nothing is currently playing.")
        return
    await player.skip()
    await ctx.send("⏭️ Skipped track.")

@bot.command(name="pause")
async def p_pause(ctx: commands.Context):
    player = get_player(ctx.guild)
    if not player.is_playing:
        await ctx.send("❌ Nothing is currently playing.")
        return
    player.pause()
    await ctx.send("⏸️ Paused playback.")

@bot.command(name="resume", aliases=["unpause"])
async def p_resume(ctx: commands.Context):
    player = get_player(ctx.guild)
    player.resume()
    await ctx.send("▶️ Resumed playback.")

@bot.command(name="stop", aliases=["leave", "dc"])
async def p_stop(ctx: commands.Context):
    player = get_player(ctx.guild)
    await player.stop()
    await ctx.send("⏹️ Stopped playback and cleared queue.")

@bot.command(name="nowplaying", aliases=["np"])
async def p_nowplaying(ctx: commands.Context):
    player = get_player(ctx.guild)
    if not player.current_track:
        await ctx.send("❌ Nothing is currently playing.")
        return
    embed = now_playing_embed(player.current_track, player)
    view = PlayerControlView(player)
    await ctx.send(embed=embed, view=view)

@bot.command(name="queue", aliases=["q"])
async def p_queue(ctx: commands.Context):
    player = get_player(ctx.guild)
    if not player.queue and not player.current_track:
        await ctx.send("📭 Queue is currently empty.")
        return
    embed = queue_embed(player.queue, page=1, current=player.current_track)
    view = QueuePaginationView(player)
    await ctx.send(embed=embed, view=view)

@bot.command(name="lyrics", aliases=["l"])
async def p_lyrics(ctx: commands.Context, *, query: str = None):
    player = get_player(ctx.guild)
    track_title = query or (player.current_track.title if player.current_track else None)
    if not track_title:
        await ctx.send("❌ Provide a song name or play a track first.")
        return
    async with ctx.typing():
        lyrics_data = await fetch_lyrics(track_title)
        embed = lyrics_embed(track_title, lyrics_data)
        await ctx.send(embed=embed)

@bot.command(name="volume", aliases=["vol", "v"])
async def p_volume(ctx: commands.Context, volume: int):
    if not 1 <= volume <= 100:
        await ctx.send("❌ Volume must be between 1 and 100.")
        return
    player = get_player(ctx.guild)
    player.set_volume(volume / 100.0)
    await ctx.send(f"🔊 Volume set to `{volume}%`.")

@bot.command(name="panel")
async def p_panel(ctx: commands.Context):
    player = get_player(ctx.guild)
    view = ControlDashboardView(player)
    embed = discord.Embed(
        title="🎛️ Vers Interactive Control Panel",
        description="Click buttons below to control playback, volume, and view lyrics.",
        color=EMBED_COLOR
    )
    await ctx.send(embed=embed, view=view)

@bot.command(name="spot", aliases=["spotify", "vers"])
async def p_spot(ctx: commands.Context, action: str, *, query: str = ""):
    """Control local Vers / Spotify desktop player from Discord!"""
    action = action.lower()
    import urllib.parse
    async with aiohttp.ClientSession() as session:
        try:
            if action in ["play", "p"]:
                if query:
                    async with session.get(f"http://127.0.0.1:5588/api/search?q={urllib.parse.quote(query)}") as r:
                        data = await r.json()
                        tracks = data.get("tracks", {}).get("items", [])
                        if tracks:
                            track = tracks[0]
                            await session.post("http://127.0.0.1:5588/api/player/play", json={"uris": [track["uri"]]})
                            await ctx.send(f"🎧 Playing on PC Vers Player: **{track['name']}** by {track['artists'][0]['name']}")
                        else:
                            await ctx.send(f"❌ No track found on Spotify for `{query}`")
                else:
                    await session.post("http://127.0.0.1:5588/api/player/play")
                    await ctx.send("▶️ Resumed local Vers desktop player.")
            elif action in ["pause"]:
                await session.post("http://127.0.0.1:5588/api/player/pause")
                await ctx.send("⏸️ Paused local Vers desktop player.")
            elif action in ["next", "skip"]:
                await session.post("http://127.0.0.1:5588/api/player/next")
                await ctx.send("⏭️ Skipped track on local Vers desktop player.")
            elif action in ["prev", "previous"]:
                await session.post("http://127.0.0.1:5588/api/player/previous")
                await ctx.send("⏮️ Playing previous track on local Vers desktop player.")
            elif action in ["np", "status"]:
                async with session.get("http://127.0.0.1:5588/api/status") as r:
                    data = await r.json()
                    item = data.get("player", {}).get("item") if data.get("player") else None
                    if item:
                        await ctx.send(f"🎶 Now Playing on PC: **{item['name']}** - {item['artists'][0]['name']}")
                    else:
                        await ctx.send("❌ Local Vers desktop player is not currently active.")
            else:
                await ctx.send("Usage: `!spot play <song>`, `!spot pause`, `!spot next`, `!spot np`")
        except Exception as e:
            await ctx.send(f"⚠️ Could not reach local Vers server: {e}")

async def main_async():
    # Always start Activity web server on port 3000 first
    try:
        await activity_server.start()
    except Exception as e:
        print(f"[Activity Server Error] {e}")

    if not DISCORD_BOT_TOKEN or DISCORD_BOT_TOKEN == "YOUR_DISCORD_BOT_TOKEN_HERE":
        print("=" * 65)
        print("  ✅ Vers Activity Server is RUNNING on port 3000!")
        print("  🌐 Refresh your browser at your Cloudflare URL — it will load now!")
        print("")
        print("  ℹ️  When you are ready to connect the Discord Bot commands,")
        print("      just add DISCORD_BOT_TOKEN in /home/sanchit/Projects/VersBot/.env")
        print("=" * 65)
        # Keep server running so tunnel works immediately
        await asyncio.Event().wait()
    else:
        try:
            async with bot:
                await bot.start(DISCORD_BOT_TOKEN)
        except Exception as e:
            print(f"[Bot Error] {e}")
            print("Keeping Activity Server running...")
            await asyncio.Event().wait()

def main():
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\nShutting down Vers...")

if __name__ == "__main__":
    main()
