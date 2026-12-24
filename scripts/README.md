# Admin signing keys

Writes to `POST /api/matches` must be signed by a registered admin key. Reads are
unchanged and stay public.

## How it works

Each admin generates an **Ed25519 keypair inside their own browser**. The private
half is created as a non-extractable `CryptoKey` and stored in IndexedDB: no
script can read it back out — not even the page that made it — so it cannot be
copied off the device, and it only ever signs while the admin is on this site.
Only the public key is registered on the server.

Every write is signed over a canonical string that binds the request together:

```
SSC-ED25519-V1 \n POST \n /api/matches \n <key id> \n <unix ts> \n <nonce> \n <sha256 of body>
```

so a captured request cannot be edited, replayed, or aimed at a different path.
The server additionally rejects timestamps more than `SIG_MAX_SKEW_SECONDS`
(default 300) from now, and remembers each nonce for at least twice that window.

The key id is the first 16 hex characters of `sha256(public key)`, so a key id
and a public key can never be mismatched in transit.

## Adding an admin

1. **They** open `https://<host>/admin/enroll` on the device they'll use, enter a
   label, and click *Generate signing key*. Needs a secure context (HTTPS or
   localhost) and Chrome 137+, Safari 17+, or Firefox 130+.
2. The page shows a key id and a public key, plus a ready-made command. Neither
   value is secret — Slack, Signal, or email are all fine.
3. **You** run it against the database:

   ```sh
   python3 scripts/register_key.py --key-id 3f2a... --pubkey AbC...= --label "Nate laptop"
   ```

   No restart needed; the next request picks it up.
4. They go to `/add-match` and submit. The form signs automatically and shows
   which key it is signing as.

One enrollment per device: the key cannot be moved or backed up, which is the
point. An admin with a laptop and a phone registers two keys.

## Managing keys

```sh
python3 scripts/register_key.py --list             # who can write
python3 scripts/register_key.py --revoke 3f2a...   # immediate, takes effect on the next request
```

Add `--db /path/to/data.sqlite` to target a different database; it defaults to
`data/data.sqlite` in the repo, which is the same file the container mounts at
`/data/data.sqlite`. The script is stdlib-only, so it runs on the host without
installing the app's dependencies. On Linux the container creates the database
as root, so put `sudo` in front of commands that change it.

If a device is lost, revoke its key id — the private key is bound to that browser
profile, so revocation is the whole recovery story. Have the admin enroll again
on a replacement device.

## Auditing

Every accepted and rejected write lands in the `audits` table:

```sh
python3 - <<'PY'
import sqlite3
db = sqlite3.connect("data/data.sqlite")
for r in db.execute("SELECT ts, key_id, signature_valid, ip, note FROM audits ORDER BY ts DESC LIMIT 20"):
    print(r)
PY
```

Matches also carry `matches.created_by_key_id`, so every row is attributable to
the device that submitted it.
