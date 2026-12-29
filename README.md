# Vers — Discord In-App Activity & Music Bot (BitChord Edition)

> A modern, interactive **Discord Activity** and **Music Bot** built on the **BitChord** core architecture with a full in-app glassmorphism UI, real-time LRCLIB synchronized lyrics, YouTube Music search, and Listen Together party sync.

---

## 🌟 Key Features

### 🚀 1. In-App Discord Activity (Embedded App SDK)
* **Runs Directly Inside Discord:** Click `/activity` or the rocket icon 🚀 in voice channels to open the embedded Vers web player right inside the Discord client on desktop, web, or mobile.
* **Apple Music & BitChord Aesthetic:** Dynamic glowing mesh ambient backdrop, frosted glass styling, spinning vinyl artwork, and sleek typography.
* **Multiplayer Room Sync:** Everyone in the voice channel Activity listens together in real time over WebSockets. Track skips, pause/play, seek, and queue modifications stay synced.
* **Real-time Synced Lyrics:** Powered by LRCLIB with auto-scrolling karaoke-style line highlights.
* **Live Search Shelf:** Search YouTube Music and add songs to the queue without leaving the Discord Activity.

### 🎛️ 2. Rich UI-Based Discord Chat Responses
* **/search `<query>`:** Responds with an interactive **Discord Dropdown Select Menu** (`discord.ui.Select`) displaying top search results with thumbnails and durations. Selecting a track immediately queues and plays it!
* **/activity:** Generates an official voice channel Activity Invite with a **"🚀 Join Activity in Discord"** button.
* **/panel:** Posts a full interactive music dashboard with clickable buttons:
  * `⏮️ Prev`, `⏯️ Play/Pause`, `⏭️ Skip`, `⏹️ Stop`
  * `🔉 Vol -10%`, `🔊 Vol +10%`, `📜 View Lyrics`
  * `🚀 Launch In-App Activity`
* **/nowplaying:** Displays a live card with visual progress bar (`🔘▬▬▬▬▬▬▬▬`), bitrate badges, and control buttons.
* **/queue:** Interactive paginated queue browser (`⬅️ Prev`, `➡️ Next`).

---

## 🚀 Quick Setup Guide

### Step 1: Create Your Discord Application
1. Go to the [Discord Developer Portal](https://discord.com/developers/applications).
2. Click **New Application** and name it `Vers` (or whatever you prefer).
3. Under the **Bot** tab:
   - Click **Reset Token** and copy the **Bot Token**.
   - Under **Privileged Gateway Intents**, turn on:
     - ✅ **Message Content Intent**
     - ✅ **Server Members Intent**
4. Under **General Information** / **OAuth2**:
   - Copy your **Client ID** (Application ID) and **Client Secret**.
5. Under **OAuth2 ➔ URL Generator**:
   - Scopes: check `bot`, `applications.commands`.
   - Bot Permissions: check `Connect`, `Speak`, `Send Messages`, `Embed Links`, `Create Instant Invite`, `Use Slash Commands`.
   - Open the generated invite URL to add the bot to your Discord server.

### Step 2: Configure Activity Feature in Discord Portal
1. In your application on the Developer Portal, go to **Activities** (or **App Embed**).
2. In **URL Mappings**:
   - Add your tunnel URL (e.g. using `cloudflared tunnel --url http://localhost:3000` or ngrok).
   - Set the default URL to your tunnel URL.

### Step 3: Configure Environment Variables
Open `/home/sanchit/Projects/VersBot/.env` and fill in your values:

```env
DISCORD_BOT_TOKEN=your_bot_token_here
DISCORD_CLIENT_ID=your_client_id_here
DISCORD_CLIENT_SECRET=your_client_secret_here

ACTIVITY_HOST=0.0.0.0
ACTIVITY_PORT=3000
ACTIVITY_URL=http://localhost:3000
```

### Step 4: Run the Bot & Activity Server
One script launches both the Discord Bot and the Activity Web Server:

```bash
cd /home/sanchit/Projects/VersBot
./run.sh
```

---

## 📜 Commands Reference

| Slash Command | UI Response & Action |
|---|---|
| `/activity` | Generates a Discord Activity Invite with a **"🚀 Join Activity In Discord"** button |
| `/search <query>` | Interactive **Dropdown Select Menu** with top YouTube Music results |
| `/panel` | Full persistent interactive music control dashboard |
| `/play <query>` | Plays from YouTube / YT Music / Spotify with rich Now Playing card |
| `/nowplaying` | Live track card with progress bar, codec badges, and UI action buttons |
| `/lyrics [query]` | Real-time plain and synced lyrics from LRCLIB |
| `/queue [page]` | Interactive paginated queue viewer (`⬅️ Prev`, `➡️ Next`) |
| `/pause` & `/resume` | Pause or resume playback |
| `/skip` & `/prev` | Skip or replay previous song |
| `/volume <1-100>` | Adjust stream volume |
| `/shuffle` | Randomize the current queue |
| `/loop <mode>` | Repeat current track or entire queue |
| `/party_create` | Create a BitChord Listen Together party room |
| `/party_join <code>`| Sync voice channel playback with BitChord mobile / web app |
| `/party_leave` | Disconnect from party session |
| `/stop` | Stop playback, clear queue, and leave voice |
| `/help` | Complete help guide |

---

## 🌐 Running In-App Activity Outside Discord (Standalone Preview)
You can also preview and test the Vers Activity UI in any standard web browser by opening:
`http://localhost:3000`
It automatically detects standalone mode and provides full search, audio playback, and synchronized lyrics!
