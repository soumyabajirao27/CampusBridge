from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "campusbridge.db"
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_migrations():
    """Safely add new columns to existing SQLite tables without losing data."""
    from sqlalchemy import text
    Base.metadata.create_all(bind=engine)
    migrations = {
        "queries": [
            ("severity", "VARCHAR(20) DEFAULT 'Moderate'"),
            ("urgency", "VARCHAR(20) DEFAULT 'Medium'"),
            ("routing_level", "VARCHAR(30) DEFAULT 'L3_Department'"),
            ("priority_rationale", "TEXT DEFAULT ''"),
            ("response_due_at", "DATETIME"),
            ("resolution_due_at", "DATETIME"),
            ("first_responded_at", "DATETIME"),
            ("sla_paused_at", "DATETIME"),
            ("sla_paused_seconds", "INTEGER DEFAULT 0"),
            ("sla_status", "VARCHAR(20) DEFAULT 'on_track'"),
            ("reopened_count", "INTEGER DEFAULT 0"),
            ("reopen_reason", "TEXT DEFAULT ''"),
            ("language", "VARCHAR(10) DEFAULT 'en'"),
            ("original_text", "TEXT DEFAULT ''"),
            ("translated_text", "TEXT DEFAULT ''"),
            ("detected_intent", "VARCHAR(80) DEFAULT ''"),
            ("ai_confidence", "FLOAT DEFAULT 0.0"),
            ("ai_reasoning", "TEXT DEFAULT ''"),
            ("missing_info", "TEXT DEFAULT ''"),
            ("recommended_action", "TEXT DEFAULT ''"),
            ("requires_human_review", "BOOLEAN DEFAULT 0"),
            ("parent_incident_id", "INTEGER"),
            ("is_cross_department", "BOOLEAN DEFAULT 0"),
        ],
        "query_responses": [
            ("is_internal_note", "BOOLEAN DEFAULT 0"),
        ],
    }
    with engine.connect() as conn:
        for table, cols in migrations.items():
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            }
            for col_name, col_def in cols:
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"))
        conn.commit()
