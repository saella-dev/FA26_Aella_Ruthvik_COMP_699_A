import os
import sqlite3
from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS manuscript_fragments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    fragment_identifier TEXT NOT NULL UNIQUE,
    description TEXT,
    page_number TEXT,
    manuscript_reference TEXT,
    transcription TEXT,
    image_filename TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fragment_type TEXT NOT NULL DEFAULT 'orphan',
    collection_name TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS fragment_matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_fragment_id INTEGER NOT NULL REFERENCES manuscript_fragments(id) ON DELETE CASCADE,
    candidate_fragment_id INTEGER NOT NULL REFERENCES manuscript_fragments(id) ON DELETE CASCADE,
    score REAL NOT NULL,
    visual_score REAL,
    text_score REAL,
    method TEXT NOT NULL DEFAULT 'visual-edge + transcription baseline',
    review_status TEXT NOT NULL DEFAULT 'pending',
    review_notes TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(source_fragment_id, candidate_fragment_id)
);
CREATE TABLE IF NOT EXISTS reconstructions (
 id INTEGER PRIMARY KEY, source_id INTEGER REFERENCES manuscript_fragments(id) ON DELETE CASCADE,
 candidate_id INTEGER REFERENCES manuscript_fragments(id) ON DELETE CASCADE,
 x INTEGER NOT NULL, y INTEGER NOT NULL, angle INTEGER NOT NULL, notes TEXT, png BLOB NOT NULL,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS known_pairs (
 source_id INTEGER REFERENCES manuscript_fragments(id) ON DELETE CASCADE,
 candidate_id INTEGER REFERENCES manuscript_fragments(id) ON DELETE CASCADE,
 PRIMARY KEY(source_id,candidate_id)
);
"""

def get_db():
    if "db" not in g:
        path = current_app.config["DATABASE"]
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        g.db = sqlite3.connect(path, timeout=20)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA busy_timeout = 20000")
    return g.db

def init_db():
    db = get_db()
    db.executescript(SCHEMA)
    fragment_cols = {r["name"] for r in db.execute("PRAGMA table_info(manuscript_fragments)")}
    migrations = {
        "fragment_type": "ALTER TABLE manuscript_fragments ADD COLUMN fragment_type TEXT NOT NULL DEFAULT 'orphan'",
        "collection_name": "ALTER TABLE manuscript_fragments ADD COLUMN collection_name TEXT",
        "updated_at": "ALTER TABLE manuscript_fragments ADD COLUMN updated_at TEXT",
    }
    for col, sql in migrations.items():
        if col not in fragment_cols:
            db.execute(sql)

    match_cols = {r["name"] for r in db.execute("PRAGMA table_info(fragment_matches)")}
    match_migrations = {
        "metadata_score": "ALTER TABLE fragment_matches ADD COLUMN metadata_score REAL",
        "shared_keywords": "ALTER TABLE fragment_matches ADD COLUMN shared_keywords TEXT",
        "page_score": "ALTER TABLE fragment_matches ADD COLUMN page_score REAL",
        "visual_score": "ALTER TABLE fragment_matches ADD COLUMN visual_score REAL",
        "text_score": "ALTER TABLE fragment_matches ADD COLUMN text_score REAL",
        "review_status": "ALTER TABLE fragment_matches ADD COLUMN review_status TEXT NOT NULL DEFAULT 'pending'",
        "review_notes": "ALTER TABLE fragment_matches ADD COLUMN review_notes TEXT",
    }
    for col, sql in match_migrations.items():
        if col not in match_cols:
            db.execute(sql)
    db.executescript("""CREATE INDEX IF NOT EXISTS idx_fragments_type ON manuscript_fragments(fragment_type);
CREATE INDEX IF NOT EXISTS idx_fragments_collection ON manuscript_fragments(collection_name);
CREATE INDEX IF NOT EXISTS idx_matches_source_score ON fragment_matches(source_fragment_id, score DESC);
CREATE INDEX IF NOT EXISTS idx_fragments_created ON manuscript_fragments(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_fragments_identifier ON manuscript_fragments(fragment_identifier);
""")
    db.commit()

def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_app(app):
    app.config.setdefault("DATABASE", os.path.join(app.instance_path, "manuscripts.sqlite3"))
    app.teardown_appcontext(close_db)
