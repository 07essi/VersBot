// Vers Discord Activity Client
// Integrated with @discord/embedded-app-sdk & BitChord Room Sync

let discordSdk = null;
let currentChannelId = "global";
let currentUser = { username: "Guest User", avatar: null };

// State
let ws = null;
let currentTrack = null;
let queue = [];
let isPlaying = false;
let syncedLyrics = [];
let loopMode = "off"; // off, track, queue
let searchTimeout = null;

// DOM Elements
const audioPlayer = document.getElementById("audio-player");
const searchInput = document.getElementById("search-input");
const searchModal = document.getElementById("search-modal");
const searchResultsList = document.getElementById("search-results-list");
const trackArt = document.getElementById("track-art");
const artworkWrapper = document.getElementById("artwork-wrapper");
const trackTitle = document.getElementById("track-title");
const trackArtist = document.getElementById("track-artist");
const progressContainer = document.getElementById("progress-container");
const progressFill = document.getElementById("progress-fill");
const timeCurrent = document.getElementById("time-current");
const timeTotal = document.getElementById("time-total");
const btnPlayPause = document.getElementById("btn-playpause");
const btnPrev = document.getElementById("btn-prev");
const btnNext = document.getElementById("btn-next");
const btnShuffle = document.getElementById("btn-shuffle");
const btnLoop = document.getElementById("btn-loop");
const volumeSlider = document.getElementById("volume-slider");
const tabQueueBtn = document.getElementById("tab-queue-btn");
const tabLyricsBtn = document.getElementById("tab-lyrics-btn");
const tabQueueContent = document.getElementById("tab-queue-content");
const tabLyricsContent = document.getElementById("tab-lyrics-content");
const queueList = document.getElementById("queue-list");
const queueCount = document.getElementById("queue-count");
const lyricsContainer = document.getElementById("lyrics-container");
const roomBadge = document.getElementById("room-badge");
const userName = document.getElementById("user-name");
const userAvatar = document.getElementById("user-avatar");

// 1. Initialize Discord Embedded App SDK
async function initDiscord() {
  try {
    const urlParams = new URLSearchParams(window.location.search);
    const clientId = urlParams.get("client_id") || window.DISCORD_CLIENT_ID || "123456789012345678";

    // Attempt to load Discord SDK
    const { DiscordSDK } = await import("https://cdn.jsdelivr.net/npm/@discord/embedded-app-sdk@2.5.0/+esm");
    discordSdk = new DiscordSDK(clientId);
    await discordSdk.ready();

    currentChannelId = discordSdk.channelId || "discord-vc";
    roomBadge.textContent = "🟢 Discord Activity";
    roomBadge.style.color = "#38bdf8";

    // Attempt OAuth authorize if in Discord
    try {
      const { code } = await discordSdk.commands.authorize({
        client_id: clientId,
        response_type: "code",
        state: "",
        prompt: "none",
        scope: ["identify", "guilds"]
      });
      // Send code to backend
      const tokenRes = await fetch("/api/token", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code })
      });
      const tokenData = await tokenRes.json();
      if (tokenData.access_token) {
        // Authenticate SDK
        const auth = await discordSdk.commands.authenticate({ access_token: tokenData.access_token });
        if (auth && auth.user) {
          currentUser = auth.user;
          userName.textContent = currentUser.username;
          if (currentUser.avatar) {
            userAvatar.src = `https://cdn.discordapp.com/avatars/${currentUser.id}/${currentUser.avatar}.png?size=64`;
          }
        }
      }
    } catch (authErr) {
      console.warn("Discord SDK authorization optional:", authErr);
    }
  } catch (err) {
    console.log("Running in standalone preview mode (outside Discord client):", err.message);
    roomBadge.textContent = "🟡 Standalone Mode";
    roomBadge.style.color = "#f59e0b";
  }

  // Connect WebSocket
  initWebSocket();
}

// 2. WebSocket Multiplayer Sync
function initWebSocket() {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const wsUrl = `${protocol}//${window.location.host}/ws?room=${encodeURIComponent(currentChannelId)}`;

  ws = new WebSocket(wsUrl);

  ws.onopen = () => {
    console.log("[WS] Connected to room sync:", currentChannelId);
  };

  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      if (msg.type === "state") {
        applyRoomState(msg.state);
      } else if (msg.type === "queue") {
        queue = msg.queue || [];
        renderQueue();
      }
    } catch (e) {
      console.error("[WS] Message error:", e);
    }
  };

  ws.onclose = () => {
    console.log("[WS] Disconnected, reconnecting in 3s...");
    setTimeout(initWebSocket, 3000);
  };
}

function broadcast(payload) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(payload));
  }
}

function applyRoomState(state) {
  if (!state) return;
  queue = state.queue || [];
  renderQueue();

  if (state.currentTrack && (!currentTrack || currentTrack.id !== state.currentTrack.id)) {
    loadTrack(state.currentTrack, false);
  }

  if (state.isPlaying && audioPlayer.paused) {
    audioPlayer.play().catch(() => {});
    setIsPlaying(true);
  } else if (!state.isPlaying && !audioPlayer.paused) {
    audioPlayer.pause();
    setIsPlaying(false);
  }

  if (state.position !== undefined && Math.abs(audioPlayer.currentTime - state.position) > 3) {
    audioPlayer.currentTime = state.position;
  }
}

// 3. Audio & Track Management
async function loadTrack(track, triggerBroadcast = true) {
  currentTrack = track;
  trackTitle.textContent = track.title || "Unknown Title";
  trackArtist.textContent = track.artist || "YouTube Music";
  if (track.thumbnail) {
    trackArt.src = track.thumbnail;
  }

  // Fetch Stream URL
  try {
    const res = await fetch(`/api/stream?id=${encodeURIComponent(track.id || "")}&url=${encodeURIComponent(track.url || "")}`);
    const data = await res.json();
    if (data.streamUrl) {
      audioPlayer.src = data.streamUrl;
      audioPlayer.play().catch(e => console.log("Auto-play blocked, awaiting user click:", e));
      setIsPlaying(true);

      if (triggerBroadcast) {
        broadcast({
          type: "play",
          track: track,
          position: 0
        });
      }

      // Fetch Lyrics
      fetchTrackLyrics(track.title, track.artist, track.duration);
    }
  } catch (err) {
    console.error("Failed to load stream:", err);
  }
}

function setIsPlaying(playing) {
  isPlaying = playing;
  if (playing) {
    btnPlayPause.textContent = "⏸️";
    artworkWrapper.classList.add("playing");
  } else {
    btnPlayPause.textContent = "▶️";
    artworkWrapper.classList.remove("playing");
  }
}

// 4. Lyrics Engine (LRCLIB)
async function fetchTrackLyrics(title, artist, duration) {
  syncedLyrics = [];
  lyricsContainer.innerHTML = '<p style="text-align:center; color:var(--text-muted); padding:30px;">Loading lyrics from LRCLIB...</p>';

  try {
    const cleanTitle = title.replace(/\(.*?\)|\[.*?\]/g, "").trim();
    const res = await fetch(`/api/lyrics?track=${encodeURIComponent(cleanTitle)}&artist=${encodeURIComponent(artist || "")}&duration=${duration || 0}`);
    const data = await res.json();

    if (data.syncedLyrics) {
      parseSyncedLyrics(data.syncedLyrics);
    } else if (data.plainLyrics) {
      lyricsContainer.innerHTML = `<div style="white-space: pre-wrap; font-size: 1.1rem; line-height: 1.6; color: #cbd5e1;">${data.plainLyrics}</div>`;
    } else if (data.instrumental) {
      lyricsContainer.innerHTML = '<p style="text-align:center; color:var(--text-muted); padding:30px;">🎷 Instrumental Track</p>';
    } else {
      lyricsContainer.innerHTML = '<p style="text-align:center; color:var(--text-muted); padding:30px;">No lyrics found on LRCLIB.</p>';
    }
  } catch (e) {
    lyricsContainer.innerHTML = '<p style="text-align:center; color:var(--text-muted); padding:30px;">No lyrics available.</p>';
  }
}

function parseSyncedLyrics(lrcText) {
  syncedLyrics = [];
  lyricsContainer.innerHTML = "";

  const lines = lrcText.split("\n");
  const regex = /\[(\d{2}):(\d{2})\.(\d{2,3})\](.*)/;

  lines.forEach((line) => {
    const match = regex.exec(line);
    if (match) {
      const minutes = parseInt(match[1]);
      const seconds = parseInt(match[2]);
      const ms = parseFloat("0." + match[3]);
      const time = minutes * 60 + seconds + ms;
      const text = match[4].trim();

      if (text) {
        const el = document.createElement("div");
        el.className = "lyric-line";
        el.textContent = text;
        el.onclick = () => {
          audioPlayer.currentTime = time;
          broadcast({ type: "seek", position: time });
        };
        lyricsContainer.appendChild(el);
        syncedLyrics.push({ time, text, el });
      }
    }
  });

  if (syncedLyrics.length === 0) {
    lyricsContainer.innerHTML = '<p style="text-align:center; color:var(--text-muted); padding:30px;">No timed lyrics available.</p>';
  }
}

function updateLyricsHighlight(currentTime) {
  if (syncedLyrics.length === 0) return;

  let activeIndex = -1;
  for (let i = 0; i < syncedLyrics.length; i++) {
    if (currentTime >= syncedLyrics[i].time) {
      activeIndex = i;
    } else {
      break;
    }
  }

  syncedLyrics.forEach((item, index) => {
    if (index === activeIndex) {
      if (!item.el.classList.contains("active")) {
        item.el.classList.add("active");
        item.el.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    } else {
      item.el.classList.remove("active");
    }
  });
}

// 5. Scrubber & Time Updates
audioPlayer.ontimeupdate = () => {
  const current = audioPlayer.currentTime || 0;
  const total = audioPlayer.duration || currentTrack?.duration || 0;

  timeCurrent.textContent = formatTime(current);
  timeTotal.textContent = formatTime(total);

  if (total > 0) {
    const pct = (current / total) * 100;
    progressFill.style.width = `${pct}%`;
  }

  updateLyricsHighlight(current);
};

audioPlayer.onended = () => {
  if (loopMode === "track") {
    audioPlayer.currentTime = 0;
    audioPlayer.play();
  } else if (queue.length > 0) {
    const nextTrack = queue.shift();
    if (loopMode === "queue" && currentTrack) {
      queue.push(currentTrack);
    }
    loadTrack(nextTrack);
    broadcast({ type: "queue_remove", index: 0 });
  } else {
    setIsPlaying(false);
  }
};

progressContainer.onclick = (e) => {
  const rect = progressContainer.getBoundingClientRect();
  const clickX = e.clientX - rect.left;
  const pct = Math.max(0, Math.min(1, clickX / rect.width));
  const total = audioPlayer.duration || currentTrack?.duration || 0;
  if (total > 0) {
    const seekTime = pct * total;
    audioPlayer.currentTime = seekTime;
    broadcast({ type: "seek", position: seekTime });
  }
};

function formatTime(secs) {
  if (isNaN(secs) || secs <= 0) return "00:00";
  const m = Math.floor(secs / 60);
  const s = Math.floor(secs % 60);
  return `${m < 10 ? "0" : ""}${m}:${s < 10 ? "0" : ""}${s}`;
}

// 6. UI Controls
btnPlayPause.onclick = () => {
  if (audioPlayer.paused) {
    if (audioPlayer.src) {
      audioPlayer.play();
      setIsPlaying(true);
      broadcast({ type: "play", position: audioPlayer.currentTime });
    }
  } else {
    audioPlayer.pause();
    setIsPlaying(false);
    broadcast({ type: "pause", position: audioPlayer.currentTime });
  }
};

btnNext.onclick = () => {
  if (queue.length > 0) {
    const next = queue.shift();
    loadTrack(next);
    broadcast({ type: "queue_remove", index: 0 });
  }
};

btnPrev.onclick = () => {
  audioPlayer.currentTime = 0;
  broadcast({ type: "seek", position: 0 });
};

btnLoop.onclick = () => {
  if (loopMode === "off") {
    loopMode = "track";
    btnLoop.textContent = "🔂";
    btnLoop.classList.add("active");
  } else if (loopMode === "track") {
    loopMode = "queue";
    btnLoop.textContent = "🔁";
    btnLoop.classList.add("active");
  } else {
    loopMode = "off";
    btnLoop.textContent = "🔁";
    btnLoop.classList.remove("active");
  }
};

btnShuffle.onclick = () => {
  for (let i = queue.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [queue[i], queue[j]] = [queue[j], queue[i]];
  }
  renderQueue();
  broadcast({ type: "queue", queue: queue });
};

volumeSlider.oninput = (e) => {
  audioPlayer.volume = parseFloat(e.target.value);
};

// Tabs
tabQueueBtn.onclick = () => {
  tabQueueBtn.classList.add("active");
  tabLyricsBtn.classList.remove("active");
  tabQueueContent.style.display = "flex";
  tabLyricsContent.style.display = "none";
};

tabLyricsBtn.onclick = () => {
  tabLyricsBtn.classList.add("active");
  tabQueueBtn.classList.remove("active");
  tabLyricsContent.style.display = "flex";
  tabQueueContent.style.display = "none";
};

// 7. Search Handling
searchInput.oninput = (e) => {
  const q = e.target.value.trim();
  clearTimeout(searchTimeout);
  if (!q) {
    searchModal.classList.remove("visible");
    return;
  }
  searchTimeout = setTimeout(() => performSearch(q), 300);
};

async function performSearch(query) {
  try {
    const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
    const data = await res.json();
    renderSearchResults(data.results || []);
  } catch (err) {
    console.error("Search failed:", err);
  }
}

function renderSearchResults(results) {
  searchResultsList.innerHTML = "";
  if (results.length === 0) {
    searchResultsList.innerHTML = '<p style="padding: 12px; color: var(--text-muted); font-size: 0.9rem;">No results found.</p>';
    searchModal.classList.add("visible");
    return;
  }

  results.forEach((item) => {
    const div = document.createElement("div");
    div.className = "search-result-item";
    div.innerHTML = `
      <img src="${item.thumbnail}" alt="Thumbnail">
      <div style="flex: 1; min-width: 0;">
        <div style="font-size: 0.9rem; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">${item.title}</div>
        <div style="font-size: 0.75rem; color: var(--text-muted);">${item.artist} • ${formatTime(item.duration)}</div>
      </div>
      <button class="btn-ctrl" style="width: 32px; height: 32px; font-size: 0.8rem;" title="Add to Queue">➕</button>
    `;

    // Click track to play
    div.onclick = (e) => {
      if (e.target.tagName === "BUTTON") {
        queue.push(item);
        renderQueue();
        broadcast({ type: "queue_add", track: item });
        searchModal.classList.remove("visible");
        searchInput.value = "";
      } else {
        loadTrack(item);
        searchModal.classList.remove("visible");
        searchInput.value = "";
      }
    };

    searchResultsList.appendChild(div);
  });

  searchModal.classList.add("visible");
}

document.addEventListener("click", (e) => {
  if (!searchModal.contains(e.target) && e.target !== searchInput) {
    searchModal.classList.remove("visible");
  }
});

// 8. Queue Rendering
function renderQueue() {
  queueCount.textContent = queue.length;
  queueList.innerHTML = "";

  if (queue.length === 0) {
    queueList.innerHTML = '<p style="text-align: center; color: var(--text-muted); margin-top: 40px; font-size: 0.9rem;">Queue is empty.<br>Search a song to add to queue!</p>';
    return;
  }

  queue.forEach((track, idx) => {
    const item = document.createElement("div");
    item.className = "queue-item";
    item.innerHTML = `
      <img src="${track.thumbnail || ''}" alt="Art">
      <div class="queue-item-info">
        <div class="queue-item-title">${idx + 1}. ${track.title}</div>
        <div class="queue-item-artist">${track.artist}</div>
      </div>
      <button class="btn-remove-queue" title="Remove">✕</button>
    `;

    item.querySelector(".btn-remove-queue").onclick = (e) => {
      e.stopPropagation();
      queue.splice(idx, 1);
      renderQueue();
      broadcast({ type: "queue_remove", index: idx });
    };

    item.onclick = () => {
      const selected = queue.splice(idx, 1)[0];
      loadTrack(selected);
      broadcast({ type: "queue_remove", index: idx });
    };

    queueList.appendChild(item);
  });
}

// Start
initDiscord();
