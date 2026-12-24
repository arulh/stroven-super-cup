#!/usr/bin/env python3
"""Register, list and revoke admin signing keys.

Admins generate their own keypair in their browser at /admin/enroll; the private
half never leaves that device. They send you the key id and the public key (both
non-secret), and you register the public key here:

    python3 scripts/register_key.py --key-id 3f2a... --pubkey AbC...= --label "Nate laptop"
    python3 scripts/register_key.py --list
    python3 scripts/register_key.py --revoke 3f2a...

Only the standard library is required, so this runs on the host without
installing the app's dependencies. The app picks up changes on the next request;
no restart needed.
"""

import argparse
import base64
import binascii
import hashlib
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "data" / "data.sqlite"

ED25519_PUBLIC_KEY_BYTES = 32


def key_id_for(public_key: bytes) -> str:
    """Must match key_id_for() in app/admin_auth.py."""
    return hashlib.sha256(public_key).hexdigest()[:16]


def decode_pubkey(pubkey_b64: str) -> bytes:
    try:
        raw = base64.b64decode(pubkey_b64, validate=True)
    except (binascii.Error, ValueError):
        raise SystemExit("error: --pubkey is not valid base64")
    if len(raw) != ED25519_PUBLIC_KEY_BYTES:
        raise SystemExit(
            f"error: public key is {len(raw)} bytes, expected {ED25519_PUBLIC_KEY_BYTES}. "
            "Make sure you copied the raw Ed25519 key shown by /admin/enroll."
        )
    return raw


def connect(db_path: Path) -> sqlite3.Connection:
    if not db_path.exists():
        raise SystemExit(f"error: no database at {db_path} (pass --db to point elsewhere)")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def cmd_register(conn: sqlite3.Connection, key_id: str, pubkey_b64: str, label: str) -> None:
    raw = decode_pubkey(pubkey_b64)

    derived = key_id_for(raw)
    if key_id.lower() != derived:
        raise SystemExit(
            f"error: key id does not match the public key.\n"
            f"  given:   {key_id}\n"
            f"  derived: {derived}\n"
            "Both values must come from the same /admin/enroll screen."
        )

    existing = conn.execute(
        "SELECT public_key_b64, revoked_at FROM api_keys WHERE key_id = ?", (derived,)
    ).fetchone()
    if existing is not None:
        raise SystemExit(
            f"error: key id {derived} is already registered"
            + (" (revoked)" if existing["revoked_at"] else "")
            + ". Revoke and re-enroll on a fresh key instead of overwriting."
        )

    conn.execute(
        "INSERT INTO api_keys (key_id, label, public_key_b64, can_write, created_at, revoked_at) "
        "VALUES (?, ?, ?, 1, ?, NULL)",
        (derived, label, base64.b64encode(raw).decode(), datetime.utcnow().isoformat(sep=" ", timespec="seconds")),
    )
    conn.commit()
    print(f"registered {derived}  {label}")


def cmd_list(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT key_id, label, can_write, created_at, revoked_at FROM api_keys ORDER BY created_at"
    ).fetchall()
    if not rows:
        print("no keys registered")
        return
    print(f"{'KEY ID':<18} {'STATUS':<10} {'CREATED':<21} LABEL")
    for r in rows:
        if r["revoked_at"]:
            status = "revoked"
        elif not r["can_write"]:
            status = "read-only"
        else:
            status = "active"
        print(f"{r['key_id']:<18} {status:<10} {str(r['created_at']):<21} {r['label']}")


def cmd_revoke(conn: sqlite3.Connection, key_id: str) -> None:
    row = conn.execute("SELECT revoked_at FROM api_keys WHERE key_id = ?", (key_id,)).fetchone()
    if row is None:
        raise SystemExit(f"error: no key with id {key_id}")
    if row["revoked_at"]:
        print(f"{key_id} was already revoked at {row['revoked_at']}")
        return
    conn.execute(
        "UPDATE api_keys SET revoked_at = ?, can_write = 0 WHERE key_id = ?",
        (datetime.utcnow().isoformat(sep=" ", timespec="seconds"), key_id),
    )
    conn.commit()
    print(f"revoked {key_id}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Manage admin signing keys for match writes.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB,
                        help=f"path to the sqlite database (default: {DEFAULT_DB})")
    parser.add_argument("--key-id", help="key id shown by /admin/enroll")
    parser.add_argument("--pubkey", help="base64 public key shown by /admin/enroll")
    parser.add_argument("--label", help="human-readable name, e.g. \"Nate laptop\"")
    parser.add_argument("--list", action="store_true", help="list registered keys")
    parser.add_argument("--revoke", metavar="KEY_ID", help="revoke a key")
    args = parser.parse_args(argv)

    conn = connect(args.db)
    try:
        if args.list:
            cmd_list(conn)
        elif args.revoke:
            cmd_revoke(conn, args.revoke)
        elif args.key_id or args.pubkey or args.label:
            missing = [f for f, v in (("--key-id", args.key_id), ("--pubkey", args.pubkey),
                                      ("--label", args.label)) if not v]
            if missing:
                parser.error("registering a key requires " + ", ".join(missing))
            cmd_register(conn, args.key_id, args.pubkey, args.label)
        else:
            parser.print_help()
            return 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
