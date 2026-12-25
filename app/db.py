import os

from sqlalchemy import (
    URL,
    UUID,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    func,
)
from sqlalchemy.ext.asyncio import create_async_engine

url = URL.create(
    "postgresql+asyncpg",
    username="postgres",
    password=os.environ["POSTGRES_PASSWORD"],
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=5432,
    database="editorial",
)
engine = create_async_engine(url, pool_pre_ping=True, connect_args={"timeout": 5})
metadata = MetaData()


articles = Table(
    "articles", metadata,
    Column("id", UUID, primary_key=True, server_default=func.gen_random_uuid()),
    Column("number", Integer, Identity(), unique=True, nullable=False),
    Column("status", String, nullable=False, server_default="under_review", index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False,
           server_default=func.now(), onupdate=func.clock_timestamp()),
    Column("title", String, nullable=False),
    Column("author", String, nullable=False),
    Column("content", Text, nullable=False),
    Column("version", Integer, nullable=False, server_default="1"),
    Column("review_completed", Boolean, nullable=False, server_default="false"),
    Column("originality", Numeric),
    Column("ai_content", Numeric),
    Column("topic_matches", Boolean),
    Column("revision_required", Boolean),
    Column("revision_count", Integer, nullable=False, server_default="0"),
    Column("proofreading_result", String),
    Column("legal_result", String),
    CheckConstraint(
        "status IN ('under_review', 'returned_for_revision', 'checking', "
        "'awaiting_approval', 'approved', 'published', 'rejected', "
        "'expired', 'recalled_by_author')",
        name="ck_article_status",
    ),
    CheckConstraint("originality BETWEEN 0 AND 100"),
    CheckConstraint("ai_content BETWEEN 0 AND 100"),
    CheckConstraint("revision_count BETWEEN 0 AND 3"),
    CheckConstraint("version >= 1"),
    CheckConstraint("proofreading_result IN ('approved', 'revision')"),
    CheckConstraint("legal_result IN ('approved', 'revision', 'rejected')"),
    CheckConstraint(
        "NOT review_completed OR (originality IS NOT NULL AND ai_content IS NOT NULL "
        "AND topic_matches IS NOT NULL AND revision_required IS NOT NULL)",
        name="ck_review_fields",
    ),
)


article_history = Table(
    "article_history", metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("article_id", ForeignKey("articles.id"), nullable=False, index=True),
    Column("action", String, nullable=False),
    Column("from_status", String),
    Column("to_status", String, nullable=False),
    Column("actor_role", String, nullable=False),
    Column("actor", String, nullable=False),
    Column("comment", Text),
    Column("occurred_at", DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp()),
    Column("version", Integer, nullable=False),
    Column("content", Text),
    CheckConstraint(
        "(action = 'create' AND from_status IS NULL AND to_status = 'under_review') "
        "OR (action <> 'create' AND from_status IS NOT NULL)",
        name="ck_history_start",
    ),
)


async def add_history(connection, article, action, from_status, actor_role, actor, comment=None):
    await connection.execute(article_history.insert().values(
        article_id=article.id,
        action=action,
        from_status=from_status,
        to_status=article.status,
        actor_role=actor_role,
        actor=actor,
        comment=comment,
        version=article.version,
        content=article.content if action in ("create", "resubmit") else None,
    ))
