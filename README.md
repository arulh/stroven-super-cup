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

Docker Compose runs everything. In production, nginx serves the built dashboard and forwards API and admin requests to the backend, so the whole site uses one address:

```
Browser ── HTTPS ── Cloudflare Tunnel ── nginx (web) ──┬── dashboard files
                                                       └── backend (app) ── SQLite
```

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
│   ├── nginx.conf            Routes requests to the dashboard or backend
│   ├── public/player-images/ Player photos
│   └── src/data/playerData.json  Player profiles
├── scripts/register_key.py   Registers, lists and revokes admin keys
├── docker-compose.yml        Runs the whole site
├── .env.example              Settings template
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

```sh
mkdir -p data
docker compose up -d --build app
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

Set these in `.env` at the repository root (`cp .env.example .env` to start one). All are optional. Run `docker compose up -d` after a change.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DB_PATH` | `/data/data.sqlite` | Database path inside the container. Keep it under `/data` so it persists. |
| `ELO_K` | `32` | How far each match moves a rating |
| `SIG_MAX_SKEW_SECONDS` | `300` | Allowed difference between the admin device's clock and the server's |
| `NONCE_TTL_SECONDS` | `900` | How long used request IDs are remembered to block replays |
| `LOG_FILE` | unset | Also write logs to this file, for example `/data/app.log` |
| `COMPOSE_PROFILES` | unset | Set to `tunnel` to start Cloudflare Tunnel |
| `TUNNEL_TOKEN` | unset | Cloudflare Tunnel token. Keep it secret. |

Other websites can't call the API from a browser unless they are listed in `allow_origins` in `app/main.py`. It allows the development server, `http://localhost:3000`. The deployed site doesn't need an entry because it shares the backend's address.

### Frontend

| Variable | Default | Purpose |
| --- | --- | --- |
| `REACT_APP_API_URL` | `http://localhost:8000` in development, same address as the site in production | Backend address, without a trailing slash. Only needed if you host the two separately. |

This value is baked in when the frontend is built.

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

These steps put the site online from a Raspberry Pi 5 through [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/). The tunnel provides HTTPS and needs no open ports on your router. Any other 64-bit Linux machine works the same way.

You need:

- **64-bit** Raspberry Pi OS. Check that `uname -m` prints `aarch64`.
- [Docker Engine](https://docs.docker.com/engine/install/debian/) with the Compose plugin, and Git.
- A domain that uses Cloudflare for DNS.

### 1. Get the code and data

On the Pi:

```sh
git clone https://github.com/arulh/stroven-super-cup.git
cd stroven-super-cup
mkdir -p data
cp .env.example .env
```

To keep existing matches, copy your database to `data/data.sqlite` now. Stop the old copy of the app first (`docker compose stop`) so that the file is complete. For example, from the old machine:

```sh
scp data/data.sqlite USER@PI_ADDRESS:stroven-super-cup/data/data.sqlite
```

### 2. Start the site locally

```sh
docker compose up -d --build
curl http://localhost:8080/health
# {"ok":true}
```

The first build takes a while because the dashboard is compiled on the Pi. Nothing is reachable from other devices yet.

### 3. Create the tunnel

In the Cloudflare dashboard, create a tunnel of type **Cloudflared**. Menu names change from time to time; see [Cloudflare's guide](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/get-started/create-remote-tunnel/).

1. Copy the token from the install command it shows (the long string starting with `eyJ`). Don't run the command, because Compose runs `cloudflared` for you.
2. Add a public hostname for the tunnel, such as `ssc.example.com`, with the service type `HTTP` and the URL `web:80`.

### 4. Go live

Edit `.env` on the Pi and set:

```sh
COMPOSE_PROFILES=tunnel
TUNNEL_TOKEN=eyJ...
```

Then start the tunnel and check its log:

```sh
docker compose up -d
docker compose logs cloudflared
```

Open `https://ssc.example.com` from another device. The site restarts by itself after a reboot, as long as Docker starts on boot (`sudo systemctl enable docker`).

### 5. Enroll the admins

Follow [Set up an admin](#set-up-an-admin) using `https://ssc.example.com/admin/enroll`, then record matches at `https://ssc.example.com/add-match`. Keys created on another address have to be replaced.

### What is public

The leaderboard, match history and everything in `frontend/public/` can be seen by anyone, including player photos. PDF files are left out of the build. The enroll and add-match pages can be opened by anyone, but only registered keys can record matches.

### Update a deployment

[Back up the database](#back-up-the-database), then:

```sh
git pull
docker compose up -d --build
```

The backend creates missing tables on startup but does not alter existing ones, so changes to columns in `app/models.py` have to be applied by hand.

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

Each run overwrites `data/backup.sqlite`, so copy it to another device. This matters on a Raspberry Pi, where SD cards can wear out.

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
| `cloudflared` keeps restarting | `TUNNEL_TOKEN` in `.env` is missing or wrong. Check `docker compose logs cloudflared`. |
| Cloudflare shows a 502 error | The tunnel's service URL must be `http://web:80`, not `localhost`. |
| The dashboard build is killed on the Pi | It ran out of memory. Close other programs or add swap, then build again. |
| The dashboard is empty but the API has data | Check the browser console. A CORS error means the dashboard is on a different address from the API and isn't listed in `allow_origins`. |
| "Web Crypto needs a secure context" | Open the page over HTTPS or on `localhost`, not a plain HTTP address. |
| "Key not authorized" when adding a match | The key isn't registered in this database, or it was revoked. |
| "Timestamp outside allowed window" | Correct the clock on the admin device or server. |
| "Permission denied" or "unable to open database file" on Fedora or RHEL | SELinux may be blocking the volume. Change it to `./data:/data:Z` in `docker-compose.yml`. |
