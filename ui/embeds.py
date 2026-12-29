import discord
from config import EMBED_COLOR, EMBED_ACCENT
from audio.source import Track, format_duration
from lyrics.lrclib import LyricsResult

def create_progress_bar(progress: float, total: float, length: int = 14) -> str:
    """Create a sleek visual audio progress bar."""
    if total <= 0:
        return "▬" * length
    percent = max(0.0, min(1.0, progress / total))
    pos = int(percent * length)
    pos = min(pos, length - 1)
    
    line = list("▬" * length)
    line[pos] = "🔘"
    return "".join(line)

def now_playing_embed(track: Track, position_sec: float = 0, is_playing: bool = True, loop_mode: str = "off", volume: float = 0.5) -> discord.Embed:
    status_emoji = "▶️" if is_playing else "⏸️"
    loop_badges = {
        "off": "➡️ No Loop",
        "track": "🔂 Loop Track",
        "queue": "🔁 Loop Queue"
    }
    loop_badge = loop_badges.get(loop_mode, "➡️")

    embed = discord.Embed(
        title=f"{status_emoji} {track.title}",
        url=track.webpage_url,
        color=EMBED_COLOR
    )
    
    if track.thumbnail:
        embed.set_thumbnail(url=track.thumbnail)

    bar = create_progress_bar(position_sec, track.duration)
    current_time_str = format_duration(position_sec)
    total_time_str = track.duration_formatted

    embed.description = f"**{track.uploader}**\n\n`{current_time_str}` {bar} `{total_time_str}`"
    
    embed.add_field(name="Requested By", value=track.requester.mention if track.requester else "Unknown", inline=True)
    embed.add_field(name="Mode", value=loop_badge, inline=True)
    embed.add_field(name="Volume", value=f"🔊 {int(volume * 100)}%", inline=True)

    embed.set_footer(
        text="Vers Music • BitChord Core • 48kHz Opus Lossless Engine",
        icon_url="https://raw.githubusercontent.com/kushagrasinghx/BitChord/main/Logo.png"
    )
    return embed

def queue_embed(queue: list[Track], current_track: Track | None, page: int = 1, per_page: int = 8) -> discord.Embed:
    embed = discord.Embed(
        title="📑 Up Next in Vers Queue",
        color=EMBED_COLOR
    )
    
    if current_track:
        embed.add_field(
            name="Now Playing",
            value=f"🎵 **[{current_track.title}]({current_track.webpage_url})** — `{current_track.duration_formatted}`",
            inline=False
        )

    if not queue:
        embed.description = "*Queue is empty. Use `/play` to add more tracks!*"
        return embed

    total_pages = max(1, (len(queue) + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * per_page
    end_idx = min(start_idx + per_page, len(queue))

    lines = []
    for idx in range(start_idx, end_idx):
        t = queue[idx]
        lines.append(f"`{idx + 1}.` **[{t.title}]({t.webpage_url})** — `{t.duration_formatted}` ({t.requester.mention if t.requester else 'User'})")

    embed.description = "\n".join(lines)
    embed.set_footer(text=f"Page {page}/{total_pages} • Total queued: {len(queue)} tracks")
    return embed

def lyrics_embed(track_title: str, artist: str, lyrics_res: LyricsResult | None) -> discord.Embed:
    embed = discord.Embed(
        title=f"📜 Lyrics: {track_title}",
        color=EMBED_COLOR
    )
    if not lyrics_res or not lyrics_res.has_lyrics:
        embed.description = "No synced or plain lyrics found for this track on LRCLIB."
        return embed

    if lyrics_res.instrumental:
        embed.description = "🎷 *This track is instrumental.*"
        return embed

    # Prioritize synced lyrics, trimmed for preview if plain lyrics also exist
    lyrics_text = lyrics_res.plain_lyrics or lyrics_res.synced_lyrics
    if len(lyrics_text) > 3900:
        lyrics_text = lyrics_text[:3900] + "\n\n*[Lyrics truncated due to length]*"

    embed.description = f"**Artist:** {lyrics_res.artist_name}\n\n{lyrics_text}"
    embed.set_footer(text="Powered by LRCLIB • BitChord Lyrics Provider")
    return embed

def party_embed(code: str, party_data: dict, is_connected: bool = True) -> discord.Embed:
    embed = discord.Embed(
        title=f"🎧 BitChord Listen Together Party — Room [{code}]",
        color=EMBED_COLOR
    )
    status_str = "🟢 Connected & Syncing" if is_connected else "🔴 Disconnected"
    embed.description = f"**Status:** {status_str}\n\nJoin this room in the **Vers / BitChord mobile or web app** using code **`{code}`** to listen in sync with this voice channel!"
    
    track_title = party_data.get("track", {}).get("title", "No track loaded")
    embed.add_field(name="Current Sync Track", value=track_title, inline=False)
    
    members = party_data.get("members", [])
    members_str = ", ".join([m.get("displayName", "User") for m in members]) or "Solo host"
    embed.add_field(name=f"Party Members ({len(members)})", value=members_str, inline=False)
    
    embed.set_footer(text="BitChord WebSocket Party Engine")
    return embed
