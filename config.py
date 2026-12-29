import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "")
DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "")
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "")

COMMAND_PREFIX = os.getenv("COMMAND_PREFIX", "!")
DEFAULT_VOLUME = float(os.getenv("DEFAULT_VOLUME", "0.5"))
BITCHORD_SERVER_URL = os.getenv("BITCHORD_SERVER_URL", "https://api.bitchord.kushagrasingh.in")
AUTO_DISCONNECT_SECONDS = int(os.getenv("AUTO_DISCONNECT_SECONDS", "300"))

# Discord Activity Web Server
ACTIVITY_HOST = os.getenv("ACTIVITY_HOST", "0.0.0.0")
ACTIVITY_PORT = int(os.getenv("ACTIVITY_PORT", "3000"))
ACTIVITY_URL = os.getenv("ACTIVITY_URL", f"http://localhost:{ACTIVITY_PORT}")

# UI Theme Tokens (Vers Obsidian/Slate Theme)
EMBED_COLOR = 0x1E1E24
EMBED_ACCENT = 0x38BDF8
