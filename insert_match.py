#!/usr/bin/env python3
"""
Insert a new match at a specific date and recalculate all ELO ratings.

Usage:
    python insert_match.py <player1_handle> <player2_handle> <p1_score> <p2_score> <date>

Examples:
    python insert_match.py john jane 3 1 "2025-09-18 14:30:00"
    python insert_match.py alice bob 2 2 "2025-09-15"
"""

import os
import sys
import sqlite3
from datetime import datetime
import subprocess

DB_PATH = os.getenv("DB_PATH", "./data/data.sqlite")
DEFAULT_KEY_ID = "manual_insert"

def parse_date(date_str):
    """Parse date string in various formats."""
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        "%m/%d/%Y",
    ]

    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue

    raise ValueError(f"Could not parse date '{date_str}'. Use format like '2025-09-18 14:30:00' or '2025-09-18'")

def get_or_create_player(cursor, handle, allow_new=False):
    """Get existing player or create new one."""
    handle = handle.lower().strip()

    cursor.execute("SELECT id FROM players WHERE handle = ?", (handle,))
    row = cursor.fetchone()

    if row:
        return row[0]

    if not allow_new:
        cursor.execute("SELECT handle FROM players ORDER BY handle")
        existing = ", ".join(r[0] for r in cursor.fetchall())
        print(f"❌ Error: '{handle}' is not an existing player handle.")
        print(f"   Existing handles: {existing}")
        answer = input(f"   Create '{handle}' as a new player? [y/N] ").strip().lower()
        if answer != "y":
            raise ValueError(f"Aborted: '{handle}' not confirmed as a new player (possible typo)")

    # Create new player
    cursor.execute("""
        INSERT INTO players (handle, name, current_elo, matches_played, wins, losses, created_at)
        VALUES (?, ?, 1000.0, 0, 0, 0, ?)
    """, (handle, handle, datetime.utcnow()))

    return cursor.lastrowid

def insert_match(p1_handle, p2_handle, p1_score, p2_score, played_at_str, allow_new=False):
    """Insert a match into the database."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        # Parse the date
        played_at = parse_date(played_at_str)

        # Get or create players
        p1_id = get_or_create_player(cursor, p1_handle, allow_new=allow_new)
        p2_id = get_or_create_player(cursor, p2_handle, allow_new=allow_new)

        # Validate players are different
        if p1_id == p2_id:
            print("❌ Error: Cannot create match between the same player")
            return False

        # Insert match record
        cursor.execute("""
            INSERT INTO matches (played_at, p1_id, p2_id, p1_score, p2_score, created_at, created_by_key_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (played_at, p1_id, p2_id, p1_score, p2_score, datetime.utcnow(), DEFAULT_KEY_ID))

        match_id = cursor.lastrowid

        conn.commit()

        print(f"✅ Match inserted successfully!")
        print(f"   Match ID: {match_id}")
        print(f"   Players: {p1_handle} vs {p2_handle}")
        print(f"   Score: {p1_score}-{p2_score}")
        print(f"   Played at: {played_at}")

        return True

    except ValueError as e:
        print(f"❌ Error: {e}")
        return False
    except sqlite3.Error as e:
        print(f"❌ Database error: {e}")
        return False
    finally:
        conn.close()

def recalculate_ratings():
    """Run the ELO recalculation script."""
    print("\n🔄 Recalculating all ELO ratings...")
    try:
        result = subprocess.run(
            ["python3", "recompute_elo_ratings.py"],
            capture_output=True,
            text=True,
            check=True
        )
        print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Error recalculating ratings: {e}")
        print(e.stdout)
        print(e.stderr)
        return False

def main():
    args = sys.argv[1:]
    allow_new = "--allow-new" in args
    if allow_new:
        args.remove("--allow-new")

    if len(args) != 5:
        print("Usage: python insert_match.py <player1_handle> <player2_handle> <p1_score> <p2_score> <date> [--allow-new]")
        print("\nExamples:")
        print('  python insert_match.py john jane 3 1 "2025-09-18 14:30:00"')
        print('  python insert_match.py alice bob 2 2 "2025-09-15"')
        print('  python insert_match.py newperson bob 2 2 "2025-09-15" --allow-new')
        print("\nDate formats supported:")
        print("  - YYYY-MM-DD HH:MM:SS (e.g., 2025-09-18 14:30:00)")
        print("  - YYYY-MM-DD HH:MM (e.g., 2025-09-18 14:30)")
        print("  - YYYY-MM-DD (e.g., 2025-09-18)")
        print("  - MM/DD/YYYY (e.g., 09/18/2025)")
        print("\n--allow-new skips the confirmation prompt when creating a brand-new player.")
        sys.exit(1)

    p1_handle = args[0]
    p2_handle = args[1]

    try:
        p1_score = int(args[2])
        p2_score = int(args[3])
    except ValueError:
        print("❌ Error: Scores must be integers")
        sys.exit(1)

    if p1_score < 0 or p2_score < 0:
        print("❌ Error: Scores must be non-negative")
        sys.exit(1)

    played_at = args[4]

    # Insert the match
    if insert_match(p1_handle, p2_handle, p1_score, p2_score, played_at, allow_new=allow_new):
        # Recalculate all ratings
        if recalculate_ratings():
            print("\n✅ All done! Match inserted and ratings recalculated.")
        else:
            print("\n⚠️  Match inserted but rating recalculation failed.")
            print("   Run 'python recompute_elo_ratings.py' manually to fix ratings.")
    else:
        print("\n❌ Failed to insert match")
        sys.exit(1)

if __name__ == "__main__":
    main()
