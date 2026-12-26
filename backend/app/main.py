import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.middleware.security import SecurityHeadersMiddleware
from app.config import settings
from app.routes import auth, interviews, candidates, jobs, voice, websocket, proctoring, features
from app.database.base import Base
from app.database.session import engine
from sqlalchemy import inspect, text

logger = logging.getLogger(__name__)

# Columns added after the first release of this database. Base.metadata.create_all
# only builds missing *tables*, so new columns on existing tables are applied
# here. Every entry is idempotent and no column is ever dropped.
_NEW_COLUMNS = [
    ("interviews", "planned_questions", "JSON"),
    # user_id is nullable so pre-auth rows survive the upgrade; the API filters
    # on user_id == current_user.id, which keeps those legacy rows private.
    ("interviews", "user_id", "INTEGER REFERENCES users (id)"),
    ("job_descriptions", "user_id", "INTEGER REFERENCES users (id)"),
    ("candidates", "user_id", "INTEGER REFERENCES users (id)"),
    ("interviews", "mode", "VARCHAR DEFAULT 'assessment'"),
    ("interviews", "language", "VARCHAR DEFAULT 'en'"),
    ("interviews", "accessibility", "JSON"),
    ("interviews", "proctor_policy", "JSON"),
    ("interviews", "consent_recording", "INTEGER DEFAULT 0"),
    ("interviews", "recording_path", "VARCHAR"),
    ("interviews", "review_status", "VARCHAR DEFAULT 'unreviewed'"),
    ("interviews", "recruiter_decision", "VARCHAR"),
    ("interviews", "recruiter_notes", "TEXT"),
]


def _ensure_schema():
    """Create tables and add columns/indexes introduced after a database existed."""
    try:
        # create_all lives inside the try deliberately: it is the first statement
        # here that actually opens a connection, and Neon's serverless compute
        # suspends while idle, so a DNS/TCP blip on the first boot after a quiet
        # period is routine. Letting it escape aborted module import — and the
        # whole deploy — over something the rest of this function treats as
        # best-effort.
        Base.metadata.create_all(bind=engine)
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())

        for table, column, ddl in _NEW_COLUMNS:
            if table not in tables:
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            if column in existing:
                continue
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
            logger.info("Schema: added %s.%s", table, column)

        # Candidate email used to be globally unique, which let one account's
        # candidate block (or be overwritten by) another's. Replace it with
        # per-owner uniqueness.
        if "candidates" in tables:
            indexes = {i["name"] for i in inspect(engine).get_indexes("candidates")}
            with engine.begin() as conn:
                if "ix_candidates_email" in indexes:
                    conn.execute(text("DROP INDEX IF EXISTS ix_candidates_email"))
                    logger.info("Schema: dropped global candidates.email unique index")
                if "ix_candidates_email_user_id" not in indexes:
                    conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ix_candidates_email_user_id "
                        "ON candidates (email, user_id)"
                    ))
                    logger.info("Schema: added composite candidates (email, user_id) unique index")
        # Keep the high-cardinality, tenant-scoped feature queries indexed. These
        # are additive and safe for both SQLite and Postgres deployments.
        if "question_bank_items" in tables:
            with engine.begin() as conn:
                conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS ix_question_bank_owner_role "
                    "ON question_bank_items (user_id, role, active)"
                ))
        if "assessment_submissions" in tables:
            with engine.begin() as conn:
                conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS ix_assessment_submissions_owner_task "
                    "ON assessment_submissions (user_id, task_id, created_at)"
                ))
    except Exception as e:  # never block startup on a best-effort migration
        logger.warning("Schema ensure step failed (continuing): %s", e)


_ensure_schema()

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

# Add security headers before CORS so CORS can append its own response headers.
app.add_middleware(SecurityHeadersMiddleware)

# Set up CORS — strictly restricted to configured origins
cors_origins = settings.cors_origins
logger.info("CORS allowed origins: %s", cors_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth.router, prefix=f"{settings.API_V1_STR}/auth", tags=["Auth"])
app.include_router(jobs.router, prefix=f"{settings.API_V1_STR}/jobs", tags=["Jobs"])
app.include_router(candidates.router, prefix=f"{settings.API_V1_STR}/candidates", tags=["Candidates"])
app.include_router(interviews.router, prefix=f"{settings.API_V1_STR}/interviews", tags=["Interviews"])
app.include_router(voice.router, prefix=f"{settings.API_V1_STR}/voice", tags=["Voice"])
app.include_router(proctoring.router, prefix=f"{settings.API_V1_STR}/interviews", tags=["Proctoring"])
app.include_router(websocket.router)
app.include_router(features.router, prefix=f"{settings.API_V1_STR}/features", tags=["Product features"])

@app.get("/")
async def root():
    return {"message": "Welcome to the Agentic AI Voice Interview Platform API"}
