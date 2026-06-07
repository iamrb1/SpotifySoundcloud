# SpotifyDL

Browse your Spotify Liked Songs and download them as MP3s from SoundCloud.  
Runs entirely on your machine — no external services, no subscriptions.

---

## Setup (5 minutes)

### 1 — Get Spotify API credentials

1. Go to <https://developer.spotify.com/dashboard> and log in.
2. Click **Create app**.
3. Fill in any name/description. Set **Redirect URI** to exactly:
   ```
   http://localhost:8888/callback
   ```
4. Copy your **Client ID** and **Client Secret**.

### 2 — Add credentials to `app.py`

Open `app.py` and replace the placeholders near the top:

```python
SPOTIFY_CLIENT_ID     = "paste_your_client_id_here"
SPOTIFY_CLIENT_SECRET = "paste_your_client_secret_here"
```

You can also change:
- `DOWNLOAD_DIR` — where MP3s are saved (default: `~/Music/SpotifyDL`)
- `PORT` — local port (default: `8888`)

### 3 — Install dependencies

**Python 3** is required. Then:

```bash
pip3 install yt-dlp
```

**ffmpeg** is required for MP3 conversion:

| OS      | Command                        |
|---------|--------------------------------|
| macOS   | `brew install ffmpeg`          |
| Ubuntu  | `sudo apt install ffmpeg`      |
| Windows | Download from ffmpeg.org       |

### 4 — Run

```bash
# macOS / Linux
bash run.sh

# Or directly:
python3 app.py
```

Open <http://localhost:8888> in your browser (it opens automatically).

---

## Usage

1. Click **Connect Spotify** → authorize in the browser.
2. Your liked songs load automatically.
3. Use the **search bar** to filter by title or artist.
4. Check songs you want → click **↓ Download selected**, or click **↓** on a single row.
5. Status updates live: `queued → downloading… → ✓ done`.
6. Files land in your `DOWNLOAD_DIR` as `.mp3`.

---

## Notes

- Downloads are sourced from YouTube via `yt-dlp` — quality depends on what's available.
- The search query sent to YouTube is: `Artist - Song Title audio`
- Already-downloaded songs (status `done`) are skipped if you queue them again.
- The app has no persistent storage — status resets when you restart it.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| "No module named yt_dlp" | `pip3 install yt-dlp` |
| MP3 not created | Install ffmpeg (see above) |
| Spotify auth fails | Double-check redirect URI in dashboard matches exactly |
| Port in use | Change `PORT` in `app.py` |
