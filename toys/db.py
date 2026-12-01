"""The app's schema. The run ledger, the seen-before store and the model answer cache come
from fieldkit."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fieldkit import llm_cache, runs, seen
from fieldkit.db import DB, add_column

SCHEMA = runs.SCHEMA + seen.SCHEMA + llm_cache.SCHEMA + """
CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    key TEXT NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    price TEXT NOT NULL DEFAULT '',
    image TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]',
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    -- NULL until the model has answered; a listing is shown only once it has.
    liked INTEGER,
    dropped INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '',
    judged TEXT,
    -- The title and tags the verdict was given for; a renamed listing is judged again.
    judged_as TEXT NOT NULL DEFAULT '',
    mailed TEXT,
    photo TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    UNIQUE (source, key)
);
-- A piece's photo, kept apart from the collection so reloading the records keeps it.
CREATE TABLE IF NOT EXISTS piece_photos (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL DEFAULT '',
    photo TEXT NOT NULL DEFAULT '',
    -- The link the photo was fetched from; a link that differs is still owed a fetch.
    fetched TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS collection (
    id TEXT PRIMARY KEY,
    item TEXT NOT NULL,
    maker TEXT NOT NULL DEFAULT '',
    vendor TEXT NOT NULL DEFAULT '',
    order_ref TEXT NOT NULL DEFAULT '',
    bought TEXT NOT NULL DEFAULT '',
    gbp_paid REAL,
    currency TEXT NOT NULL DEFAULT '',
    amount REAL,
    seller_status TEXT NOT NULL DEFAULT '',
    franchise TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    delivered INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '[]',
    parcels TEXT NOT NULL DEFAULT '[]'
);
"""


def migrate(c: sqlite3.Connection) -> None:
    """Columns added after the first release go here, one ``add_column`` each."""
    # The id of the first listing of the statue this one shares with another shop; NULL when
    # alone. A head has NULL and is named by the others.
    add_column(c, "listings", "twin_of", "INTEGER")
    # A hex difference hash of the stored photo; NULL until computed, '' for no usable photo.
    add_column(c, "listings", "photo_hash", "TEXT")
    # How a member joined its group: 'photo' or 'model'; NULL for a head, or when alone.
    add_column(c, "listings", "twin_how", "TEXT")


def open_db(path: Path) -> DB:
    db = DB(path, SCHEMA, migrate)
    with runs.only(db):  # marks a sweep a restart cut off, unless one is alive right now
        pass
    return db
