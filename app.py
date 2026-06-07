import os
import json
import threading
import subprocess
import urllib.parse
import urllib.request
import http.server
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

# ─── CONFIG (edit these) ───────────────────────────────────────────────────────
SPOTIFY_CLIENT_ID     = "paste_your_client_id_here"
SPOTIFY_CLIENT_SECRET = "paste_your_client_secret_here"
REDIRECT_URI          = "http://127.0.0.1:8888/callback/"
DOWNLOAD_DIR          = str(Path.home() / "Music" / "SpotifyDL")
PORT                  = 8888
# ───────────────────────────────────────────────────────────────────────────────

Path(DOWNLOAD_DIR).mkdir(parents=True, exist_ok=True)

# In-memory state
state = {
    "access_token": None,
    "refresh_token": None,
    "songs": [],
    "download_status": {},   # track_id -> {"status": "pending|downloading|done|error", "msg": ""}
}

SCOPES = "user-library-read"

# ── HTML (single-file frontend embedded) ──────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SpotifyDL</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Syne:wght@400;700;800&family=DM+Mono:wght@300;400&display=swap');

  :root {
    --bg: #0a0a0a;
    --surface: #111;
    --border: #222;
    --green: #1DB954;
    --green-dim: #157a38;
    --text: #e8e8e8;
    --muted: #555;
    --danger: #c0392b;
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    background: var(--bg);
    color: var(--text);
    font-family: 'DM Mono', monospace;
    min-height: 100vh;
    padding: 0;
  }

  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 28px 40px 20px;
    border-bottom: 1px solid var(--border);
    position: sticky;
    top: 0;
    background: var(--bg);
    z-index: 100;
  }

  .logo {
    font-family: 'Syne', sans-serif;
    font-weight: 800;
    font-size: 1.6rem;
    letter-spacing: -1px;
  }
  .logo span { color: var(--green); }

  .header-actions { display: flex; gap: 12px; align-items: center; }

  button {
    font-family: 'DM Mono', monospace;
    cursor: pointer;
    border: none;
    border-radius: 4px;
    padding: 9px 18px;
    font-size: 0.78rem;
    font-weight: 400;
    letter-spacing: 0.5px;
    transition: all 0.15s;
  }

  .btn-green {
    background: var(--green);
    color: #000;
  }
  .btn-green:hover { background: #1ed760; transform: translateY(-1px); }

  .btn-outline {
    background: transparent;
    color: var(--text);
    border: 1px solid var(--border);
  }
  .btn-outline:hover { border-color: var(--green); color: var(--green); }

  .btn-sm {
    padding: 5px 12px;
    font-size: 0.72rem;
  }

  #main { padding: 32px 40px; }

  #login-screen {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 70vh;
    text-align: center;
    gap: 20px;
  }

  #login-screen h2 {
    font-family: 'Syne', sans-serif;
    font-size: 2rem;
    font-weight: 800;
  }

  #login-screen p { color: var(--muted); font-size: 0.85rem; max-width: 380px; line-height: 1.7; }

  .controls {
    display: flex;
    gap: 12px;
    align-items: center;
    margin-bottom: 24px;
    flex-wrap: wrap;
  }

  #search-box {
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--text);
    font-family: 'DM Mono', monospace;
    font-size: 0.8rem;
    padding: 9px 16px;
    border-radius: 4px;
    width: 280px;
    outline: none;
    transition: border-color 0.15s;
  }
  #search-box:focus { border-color: var(--green); }

  .count-badge {
    color: var(--muted);
    font-size: 0.75rem;
    margin-left: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.8rem;
  }

  thead th {
    text-align: left;
    padding: 10px 14px;
    color: var(--muted);
    border-bottom: 1px solid var(--border);
    font-weight: 400;
    letter-spacing: 1px;
    font-size: 0.7rem;
    text-transform: uppercase;
  }

  thead th:first-child { padding-left: 0; }

  tbody tr {
    border-bottom: 1px solid #161616;
    transition: background 0.1s;
  }
  tbody tr:hover { background: #141414; }

  td {
    padding: 11px 14px;
    vertical-align: middle;
  }
  td:first-child { padding-left: 0; }

  .track-name {
    font-weight: 400;
    color: var(--text);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 300px;
  }

  .artist { color: var(--muted); }
  .album  { color: var(--muted); font-size: 0.75rem; }
  .duration { color: var(--muted); font-size: 0.75rem; text-align: right; }

  .status-badge {
    display: inline-block;
    padding: 3px 9px;
    border-radius: 3px;
    font-size: 0.68rem;
    letter-spacing: 0.5px;
  }
  .status-idle        { color: var(--muted); }
  .status-pending     { background: #1a1a00; color: #ccc700; }
  .status-downloading { background: #001a0a; color: var(--green); }
  .status-done        { background: #001a0a; color: var(--green); }
  .status-error       { background: #1a0000; color: var(--danger); }

  .album-art {
    width: 36px;
    height: 36px;
    object-fit: cover;
    border-radius: 3px;
    background: var(--surface);
  }

  .no-art {
    width: 36px;
    height: 36px;
    background: var(--surface);
    border-radius: 3px;
    display: inline-block;
  }

  #loading {
    display: none;
    text-align: center;
    padding: 60px;
    color: var(--muted);
    font-size: 0.85rem;
  }

  .spinner {
    display: inline-block;
    width: 18px;
    height: 18px;
    border: 2px solid var(--border);
    border-top-color: var(--green);
    border-radius: 50%;
    animation: spin 0.7s linear infinite;
    vertical-align: middle;
    margin-right: 10px;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  #toast {
    position: fixed;
    bottom: 30px;
    right: 30px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-left: 3px solid var(--green);
    padding: 12px 20px;
    border-radius: 4px;
    font-size: 0.78rem;
    opacity: 0;
    transition: opacity 0.3s;
    pointer-events: none;
    max-width: 340px;
  }
  #toast.show { opacity: 1; }

  .select-all-row { display: flex; align-items: center; gap: 8px; }
  input[type=checkbox] { accent-color: var(--green); width: 14px; height: 14px; cursor: pointer; }

  .dl-dir {
    font-size: 0.7rem;
    color: var(--muted);
    padding: 10px 0 0;
  }
</style>
</head>
<body>
<header>
  <div class="logo">Spotify<span>DL</span></div>
  <div class="header-actions" id="header-actions">
    <span id="user-label" style="color:var(--muted);font-size:0.75rem;"></span>
  </div>
</header>

<div id="main">
  <!-- Login screen -->
  <div id="login-screen">
    <h2>Download your<br><span style="color:var(--green)">Liked Songs</span></h2>
    <p>Connect your Spotify account to browse your liked songs and download them as MP3s.</p>
    <button class="btn-green" onclick="login()">Connect Spotify</button>
    <p class="dl-dir">Downloads → <code id="dl-dir-label">~/Music/SpotifyDL</code></p>
  </div>

  <!-- Songs screen (hidden until logged in) -->
  <div id="songs-screen" style="display:none">
    <div class="controls">
      <input id="search-box" type="text" placeholder="Search tracks or artists…" oninput="filterSongs()">
      <button class="btn-outline btn-sm" onclick="loadSongs()">↻ Refresh</button>
      <button class="btn-green btn-sm" onclick="downloadSelected()">↓ Download selected</button>
      <span class="count-badge" id="count-badge"></span>
    </div>

    <div id="loading"><span class="spinner"></span>Loading liked songs…</div>

    <table id="song-table">
      <thead>
        <tr>
          <th><input type="checkbox" id="select-all" onchange="toggleAll(this)"></th>
          <th></th>
          <th>Title</th>
          <th>Artist</th>
          <th>Album</th>
          <th>Duration</th>
          <th>Status</th>
          <th></th>
        </tr>
      </thead>
      <tbody id="tbody"></tbody>
    </table>

    <p class="dl-dir">Saving to: <code id="dl-dir-label2"></code></p>
  </div>
</div>

<div id="toast"></div>

<script>
let allSongs = [];
let statusPollInterval = null;

async function login() {
  const res = await fetch('/auth/url');
  const { url } = await res.json();
  window.location.href = url;
}

async function init() {
  const res = await fetch('/api/me');
  const data = await res.json();
  if (data.logged_in) {
    showSongsScreen(data.display_name);
    loadSongs();
  }
  const dirRes = await fetch('/api/download_dir');
  const { dir } = await dirRes.json();
  document.getElementById('dl-dir-label').textContent = dir;
  const d2 = document.getElementById('dl-dir-label2');
  if (d2) d2.textContent = dir;
}

function showSongsScreen(name) {
  document.getElementById('login-screen').style.display = 'none';
  document.getElementById('songs-screen').style.display = 'block';
  if (name) document.getElementById('user-label').textContent = '♪ ' + name;
}

async function loadSongs() {
  document.getElementById('loading').style.display = 'block';
  document.getElementById('tbody').innerHTML = '';
  let offset = 0, all = [];
  while (true) {
    const res = await fetch(`/api/liked?offset=${offset}&limit=50`);
    const data = await res.json();
    all = all.concat(data.items);
    if (data.items.length < 50) break;
    offset += 50;
  }
  allSongs = all;
  document.getElementById('loading').style.display = 'none';
  renderSongs(allSongs);
  startStatusPoll();
}

function filterSongs() {
  const q = document.getElementById('search-box').value.toLowerCase();
  const filtered = allSongs.filter(s =>
    s.name.toLowerCase().includes(q) ||
    s.artists.toLowerCase().includes(q) ||
    s.album.toLowerCase().includes(q)
  );
  renderSongs(filtered);
}

function renderSongs(songs) {
  const tbody = document.getElementById('tbody');
  tbody.innerHTML = '';
  document.getElementById('count-badge').textContent = `${songs.length} tracks`;
  songs.forEach(song => {
    const status = song.status || 'idle';
    const statusText = {
      idle: '—', pending: 'queued', downloading: 'downloading…', done: '✓ done', error: '✗ error'
    }[status] || status;
    const art = song.art
      ? `<img class="album-art" src="${song.art}" alt="">`
      : `<span class="no-art"></span>`;
    const mins = Math.floor(song.duration_ms / 60000);
    const secs = String(Math.floor((song.duration_ms % 60000) / 1000)).padStart(2, '0');
    const row = document.createElement('tr');
    row.id = `row-${song.id}`;
    row.innerHTML = `
      <td><input type="checkbox" class="song-check" data-id="${song.id}"></td>
      <td>${art}</td>
      <td><div class="track-name" title="${song.name}">${song.name}</div></td>
      <td class="artist">${song.artists}</td>
      <td class="album">${song.album}</td>
      <td class="duration">${mins}:${secs}</td>
      <td><span class="status-badge status-${status}" id="status-${song.id}">${statusText}</span></td>
      <td><button class="btn-outline btn-sm" onclick="downloadOne('${song.id}')">↓</button></td>
    `;
    tbody.appendChild(row);
  });
}

function toggleAll(cb) {
  document.querySelectorAll('.song-check').forEach(c => c.checked = cb.checked);
}

function getSelectedIds() {
  return [...document.querySelectorAll('.song-check:checked')].map(c => c.dataset.id);
}

async function downloadOne(id) {
  await downloadIds([id]);
}

async function downloadSelected() {
  const ids = getSelectedIds();
  if (!ids.length) { toast('No songs selected.'); return; }
  await downloadIds(ids);
}

async function downloadIds(ids) {
  ids.forEach(id => {
    const el = document.getElementById(`status-${id}`);
    if (el) { el.className = 'status-badge status-pending'; el.textContent = 'queued'; }
  });
  await fetch('/api/download', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids })
  });
  toast(`Queued ${ids.length} song(s) for download.`);
}

function startStatusPoll() {
  if (statusPollInterval) clearInterval(statusPollInterval);
  statusPollInterval = setInterval(async () => {
    const res = await fetch('/api/status');
    const data = await res.json();
    Object.entries(data).forEach(([id, info]) => {
      const el = document.getElementById(`status-${id}`);
      if (!el) return;
      const statusText = {
        idle: '—', pending: 'queued', downloading: 'downloading…', done: '✓ done', error: '✗ error'
      }[info.status] || info.status;
      el.className = `status-badge status-${info.status}`;
      el.textContent = statusText;
      if (info.status === 'error') el.title = info.msg || '';
    });
  }, 1500);
}

function toast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 3000);
}

init();
</script>
</body>
</html>
"""

# ── Spotify helpers ────────────────────────────────────────────────────────────

def spotify_auth_url():
    params = urllib.parse.urlencode({
        "client_id": SPOTIFY_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
    })
    return f"https://accounts.spotify.com/authorize?{params}"


def spotify_token_exchange(code):
    import base64
    credentials = base64.b64encode(
        f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}".encode()
    ).decode()
    data = urllib.parse.urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
    }).encode()
    req = urllib.request.Request(
        "https://accounts.spotify.com/api/token",
        data=data,
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def spotify_get(path):
    req = urllib.request.Request(
        f"https://api.spotify.com/v1{path}",
        headers={"Authorization": f"Bearer {state['access_token']}"},
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


# ── Download worker ────────────────────────────────────────────────────────────

def download_worker(track_id, query):
    state["download_status"][track_id] = {"status": "downloading", "msg": ""}
    out_template = os.path.join(DOWNLOAD_DIR, "%(title)s.%(ext)s")

    # Try multiple SoundCloud searches — no DRM, no JS challenges
    queries = [
        f"{query}",
        f"{query} official",
        f"{query} original",
    ]

    base_cmd = [
        "/opt/homebrew/bin/yt-dlp",
        "--extract-audio",
        "--audio-format", "mp3",
        "--audio-quality", "0",
        "--no-embed-thumbnail",
        "--no-playlist",
        "--output", out_template,
    ]

    last_error = "Unknown error"
    for q in queries:
        try:
            cmd = base_cmd + [f"scsearch1:{q}"]
            print(f"[debug] Running: {' '.join(cmd)}")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            print(f"[debug] Return code: {result.returncode}")
            print(f"[debug] stderr: {result.stderr[-500:]}")
            if result.returncode == 0:
                state["download_status"][track_id] = {"status": "done", "msg": ""}
                return
            last_error = result.stderr[-500:] + result.stdout[-200:]
        except Exception as e:
            last_error = str(e)

    state["download_status"][track_id] = {"status": "error", "msg": f"All search attempts failed. Last error: {last_error}"}


# ── HTTP Handler ───────────────────────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        pass  # silence default logging

    def send_json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, html):
        body = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/":
            self.send_html(HTML)

        elif path == "/auth/url":
            self.send_json({"url": spotify_auth_url()})

        elif path in ("/callback", "/callback/"):
            code = qs.get("code", [None])[0]
            if not code:
                self.send_html("<h2>Error: no code returned from Spotify</h2>")
                return
            try:
                tokens = spotify_token_exchange(code)
                state["access_token"] = tokens["access_token"]
                state["refresh_token"] = tokens.get("refresh_token")
            except Exception as e:
                self.send_html(f"<h2>Token exchange failed: {e}</h2>")
                return
            self.send_response(302)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()

        elif path == "/api/me":
            if not state["access_token"]:
                self.send_json({"logged_in": False})
                return
            try:
                me = spotify_get("/me")
                self.send_json({"logged_in": True, "display_name": me.get("display_name", "")})
            except Exception:
                self.send_json({"logged_in": False})

        elif path == "/api/liked":
            offset = int(qs.get("offset", [0])[0])
            limit  = int(qs.get("limit",  [50])[0])
            try:
                data = spotify_get(f"/me/tracks?offset={offset}&limit={limit}")
                items = []
                for item in data.get("items", []):
                    t = item["track"]
                    if not t:
                        continue
                    art = ""
                    imgs = t.get("album", {}).get("images", [])
                    if imgs:
                        art = imgs[-1]["url"]
                    tid = t["id"]
                    items.append({
                        "id":          tid,
                        "name":        t["name"],
                        "artists":     ", ".join(a["name"] for a in t["artists"]),
                        "album":       t["album"]["name"],
                        "duration_ms": t["duration_ms"],
                        "art":         art,
                        "status":      state["download_status"].get(tid, {}).get("status", "idle"),
                    })
                self.send_json({"items": items})
            except Exception as e:
                self.send_json({"error": str(e)}, 500)

        elif path == "/api/status":
            self.send_json(state["download_status"])

        elif path == "/api/download_dir":
            self.send_json({"dir": DOWNLOAD_DIR})

        elif path == "/api/errors":
            errors = {k: v for k, v in state["download_status"].items() if v.get("status") == "error"}
            self.send_json(errors)

        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/download":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            ids = body.get("ids", [])

            def enqueue(track_ids):
                for tid in track_ids:
                    if state["download_status"].get(tid, {}).get("status") in ("downloading", "done"):
                        continue
                    state["download_status"][tid] = {"status": "pending", "msg": ""}
                    try:
                        t = spotify_get(f"/tracks/{tid}")
                        artists = ", ".join(a["name"] for a in t["artists"])
                        query = f"{artists} - {t['name']}"
                    except Exception:
                        query = tid
                    t_thread = threading.Thread(
                        target=download_worker, args=(tid, query), daemon=True
                    )
                    t_thread.start()

            threading.Thread(target=enqueue, args=(ids,), daemon=True).start()
            self.send_json({"queued": len(ids)})

        else:
            self.send_json({"error": "not found"}, 404)


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"✓ SpotifyDL running → http://localhost:{PORT}")
    print(f"✓ Downloads folder  → {DOWNLOAD_DIR}")
    server = HTTPServer(("localhost", PORT), Handler)
    webbrowser.open(f"http://localhost:{PORT}")
    server.serve_forever()