# Stroven Super Cup

A match tracker and Elo leaderboard for the Stroven Super Cup, a FIFA competition between friends. Admins record match results, the server updates each player's rating, and a web dashboard shows the standings, rivalries, streaks and rating history.

- [How it fits together](#how-it-fits-together)
- [Quick start](#quick-start)
- [Set up an admin](#set-up-an-admin)
- [Configuration](#configuration)
- [Customize the players](#customize-the-players)
- [Deployment](#deployment)
- [Maintenance](#maintenance)
- [Development](#development)
- [API reference](#api-reference)
- [Troubleshooting](#troubleshooting)

## How it fits together

| Part | Built with | Local address |
| --- | --- | --- |
| **Backend** (`app/`): JSON API, admin pages and a basic leaderboard | Python 3.11, FastAPI, SQLAlchemy | http://localhost:8000 |
| **Frontend** (`frontend/`): the full dashboard | React 19, TypeScript, Material UI | http://localhost:3000 |
| **Database** (`data/data.sqlite`): created on first start | SQLite | n/a |

Docker Compose runs the backend only. The frontend is run, built and hosted separately.

Anyone can read the data. Recording a match requires a request signed by a registered admin key.

```
.
├── app/                      Backend
│   ├── main.py               Routes and settings
│   ├── models.py             Database tables
│   ├── elo.py                Rating formula
│   ├── admin_auth.py         Signature checks for admin writes
│   ├── static/               Admin pages and basic leaderboard
│   └── Dockerfile
├── frontend/                 React dashboard
│   ├── public/player-images/ Player photos
│   └── src/data/playerData.json  Player profiles
├── scripts/register_key.py   Registers, lists and revokes admin keys
├── docker-compose.yml        Runs the backend
└── recompute_elo_ratings.py  Rebuilds all ratings from match history
```

## Quick start

You need [Git](https://git-scm.com/), [Docker](https://docs.docker.com/get-docker/) with Compose, and [Node.js](https://nodejs.org/) 20 or later.

**1. Clone the repository**

```sh
git clone https://github.com/arulh/stroven-super-cup.git
cd stroven-super-cup
```

**2. Start the backend**

Compose needs a `.env` file to exist, but it can be empty. See [Configuration](#configuration) for what can go in it.

```sh
mkdir -p data
touch .env
docker compose up -d --build
```

Check that it is running:

```sh
curl http://localhost:8000/health
# {"ok":true}
```

**3. Start the frontend**

```sh
cd frontend
npm ci
npm start
```

Open http://localhost:3000. A new database has no players or matches, so the dashboard starts out empty. Set up an admin to add some.

## Set up an admin

Each admin device has its own Ed25519 signing key. The private key is generated in the browser and can't be exported. Only the public key is registered on the server.

**1. Generate a key.** On the device that will record matches, open `/admin/enroll` on the backend (http://localhost:8000/admin/enroll locally). Enter a label and click **Generate signing key**.

This needs HTTPS or `localhost`, and Chrome 137+, Safari 17+ or Firefox 130+. The key only works on the address where it was created, so enroll again after moving from `localhost` to a real domain.

**2. Register the public key.** The enroll page shows a ready-made command. Run it on the server, from the repository root (Python 3 is required, but no packages):

```sh
sudo python3 scripts/register_key.py --key-id KEY_ID --pubkey PUBLIC_KEY --label "Device label"
```

`sudo` is needed on Linux because the container creates the database as root.

It takes effect immediately, with no restart.

**3. Record a match.** Open `/add-match` on the same device and browser, and submit a result. Player handles are converted to lowercase, and a player is created the first time their handle is used, so check the spelling.

### List or revoke keys

If a device is lost or an admin steps down, revoke their key:

```sh
python3 scripts/register_key.py --list
sudo python3 scripts/register_key.py --revoke KEY_ID
```

These commands use `data/data.sqlite`. Add `--db PATH` for a different database. See [scripts/README.md](scripts/README.md) for how signing works.

## Configuration

### Backend

Set these in `.env` at the repository root. All are optional. Run `docker compose up -d` after a change.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DB_PATH` | `/data/data.sqlite` | Database path inside the container. Keep it under `/data` so it persists. |
| `ELO_K` | `32` | How far each match moves a rating |
| `SIG_MAX_SKEW_SECONDS` | `300` | Allowed difference between the admin device's clock and the server's |
| `NONCE_TTL_SECONDS` | `900` | How long used request IDs are remembered to block replays |
| `LOG_FILE` | unset | Also write logs to this file, for example `/data/app.log` |
| `APP_HOST` | `0.0.0.0` | Address the server listens on |
| `APP_PORT` | `8000` | Port inside the container. If you change it, update `ports` in `docker-compose.yml` too. |

The websites allowed to call the API are set in code: see `allow_origins` in `app/main.py`. The default is `http://localhost:3000` only.

### Frontend

| Variable | Default | Purpose |
| --- | --- | --- |
| `REACT_APP_API_URL` | `http://localhost:8000` | Backend address, without a trailing slash |

This value is baked in when the frontend is built, so rebuild after changing it.

## Customize the players

Names, ratings and results come from the database. Photos, bios, colors and championship counts come from `frontend/src/data/playerData.json`.

To add a profile, put a photo in `frontend/public/player-images/` and add an entry to `players`. The `handle` must match the one used to record matches, ignoring case.

```json
{
  "handle": "Sam",
  "imagePath": "/player-images/sam.jpg",
  "description": "New challenger.",
  "sscWins": 0,
  "height": "5'10\"",
  "nationality": "🇨🇦 Canada",
  "playingStyle": "Balanced",
  "color": "#2a7dd1"
}
```

Players without a profile get a default image.

## Deployment

This setup uses two addresses: `ssc.example.com` for the dashboard and `api.example.com` for the backend. Replace both with your own.

Separate addresses are the simplest option because the backend and the built frontend both serve files from `/static`, which conflicts if they share one.

### 1. Allow the dashboard to call the API

In `app/main.py`, add the dashboard's address:

```python
allow_origins=["http://localhost:3000", "https://ssc.example.com"],
```

### 2. Start the backend on your server

Follow steps 1 and 2 of the [quick start](#quick-start) on the server, including the change above. The container restarts automatically after a crash or reboot, as long as Docker itself starts on boot.

If a tunnel or reverse proxy on the same machine will handle public traffic, stop exposing port 8000 to the network by changing `ports` in `docker-compose.yml`:

```yaml
ports:
  - "127.0.0.1:8000:8000"
```

### 3. Put the backend behind HTTPS

HTTPS is required, because browsers won't create or use admin keys without it. Any reverse proxy that forwards `api.example.com` to `http://localhost:8000` works.

To use [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/), you need a domain on Cloudflare and `cloudflared` installed on the server:

```sh
cloudflared tunnel login
cloudflared tunnel create ssc
cloudflared tunnel route dns ssc api.example.com
cloudflared tunnel run --url http://localhost:8000 ssc
```

The last command runs in the foreground. Once it works, set `cloudflared` up as a system service so that it survives reboots.

Check it from another device:

```sh
curl https://api.example.com/health
```

### 4. Build and host the frontend

```sh
cd frontend
npm ci
REACT_APP_API_URL=https://api.example.com npm run build
```

Upload `frontend/build/` to any static host and point `ssc.example.com` at it. Two settings matter:

- **Page fallback:** serve `index.html` for unknown paths, or refreshing a page such as `/competitors` returns a 404. With nginx, use `try_files $uri /index.html;`.
- **Builds run by the host:** use `frontend` as the root directory, `npm run build` as the build command and `build` as the output directory, and set `REACT_APP_API_URL`. Many hosts set `CI=true`, which turns lint warnings into build errors.

### 5. Enroll the admins

Follow [Set up an admin](#set-up-an-admin) using `https://api.example.com/admin/enroll`, then record matches at `https://api.example.com/add-match`.

### Update a deployment

[Back up the database](#back-up-the-database), then:

```sh
git pull
docker compose up -d --build
```

If the frontend changed, rebuild and upload it again. The backend creates missing tables on startup but does not alter existing ones, so changes to columns in `app/models.py` have to be applied by hand.

## Maintenance

### Back up the database

All match data is in `data/`, which is not tracked by Git. This makes a safe copy while the app is running:

```sh
docker compose exec -T app python - <<'PY'
import os, sqlite3
source = sqlite3.connect(os.getenv("DB_PATH", "/data/data.sqlite"))
target = sqlite3.connect("/data/backup.sqlite")
source.backup(target)
print("saved to data/backup.sqlite")
PY
```

Each run overwrites `data/backup.sqlite`, so copy it somewhere else, ideally off the server.

### Recalculate ratings

After editing or deleting matches directly in the database, rebuild the ratings from the match history:

1. Back up the database.
2. In `recompute_elo_ratings.py`, set `DB_PATH` to `./data/data.sqlite`. It points to `./data/temp.sqlite` by default. If you changed `ELO_K` in `.env`, set the same value here.
3. Run the script from the repository root with the app stopped:

```sh
docker compose stop
sudo python3 recompute_elo_ratings.py
docker compose start
```

`sudo` is needed on Linux because the container creates the database as root.

### How ratings work

Everyone starts at 1000. Ratings use the standard Elo formula, with each change multiplied by `sqrt(goal difference + 1)` so that bigger wins count for more. A draw counts as half a win for each player.

## Development

**Backend without Docker** (Python 3.11):

```sh
mkdir -p data
cd app
python3.11 -m venv ~/.venvs/ssc
source ~/.venvs/ssc/bin/activate
pip install -r requirements.txt
DB_PATH=../data/dev.sqlite python main.py
```

Run it from `app/`, because the static files are found relative to the current directory. Restart it to pick up code changes.

**Frontend:** `npm start` reloads as you edit, and `npm run build` type-checks and builds for production. `npm test` runs the tests.

## API reference

Interactive docs are at `/docs` on the backend.

| Method | Path | Returns |
| --- | --- | --- |
| `GET` | `/health` | Server status |
| `GET` | `/api/leaderboard` | Top 100 players by rating |
| `GET` | `/api/players` | All players, by handle |
| `GET` | `/api/player/{handle}` | One player and their last 20 matches |
| `GET` | `/api/player-stats` | All players with their all-time high rating |
| `GET` | `/api/matches` | All matches with rating changes, newest first |
| `GET` | `/api/rating-history` | Every player's rating after each match |
| `POST` | `/api/matches` | Records a match (signed requests only) |

The signature format is documented in `app/admin_auth.py`, and `app/static/admin/ssc-key.js` is a working client. Accepted writes and rejected signatures are logged in the `audits` table.

## Troubleshooting

| Problem | Likely cause and fix |
| --- | --- |
| Compose reports that `.env` is not found | Run `touch .env` in the repository root. |
| The dashboard is empty but the API has data | Check the browser console. A CORS error means the dashboard's address is missing from `allow_origins`. Requests to `localhost:8000` in production mean the frontend was built without `REACT_APP_API_URL`. |
| "Web Crypto needs a secure context" | Open the page over HTTPS or on `localhost`, not a plain HTTP address. |
| "Key not authorized" when adding a match | The key isn't registered in this database, or it was revoked. |
| "Timestamp outside allowed window" | Correct the clock on the admin device or server. |
| "Permission denied" or "unable to open database file" on Fedora or RHEL | SELinux may be blocking the volume. Change it to `./data:/data:Z` in `docker-compose.yml`. |
