from datetime import UTC, datetime, time

from sqlalchemy import func, select

from app import db
from app.errors import AppError, check_role, require
from app.states import Article


async def create_article(data, role, actor):
    check_role(role, "author")
    async with db.engine.begin() as connection:
        result = await connection.execute(db.articles.insert().values(
            title=data.title, content=data.content, author=actor,
        ).returning(db.articles))
        article = result.one()
        await db.add_history(connection, article, "create", None, role, actor)
        return article


async def read_article(connection, article_id, lock=False):
    query = select(db.articles).where(db.articles.c.id == article_id)
    if lock:
        query = query.with_for_update()
    result = await connection.execute(query)
    article = result.first()
    if article is None:
        raise AppError(404, "NOT_FOUND", "Статья не найдена")
    return article


async def get_article(article_id):
    async with db.engine.connect() as connection:
        return await read_article(connection, article_id)


async def get_actions(article_id, role):
    article = await get_article(article_id)
    return {"actions": Article(article).actions_for(role)}


async def action_comment(connection, article, action, comment):
    if action == "reject_by_criteria":
        reasons = []
        if article.originality < 85:
            reasons.append("Оригинальность менее 85 %")
        if article.ai_content > 0:
            reasons.append("Доля ИИ-контента превышает 0 %")
        if not article.topic_matches:
            reasons.append("Статья не соответствует тематике издания")
        return "; ".join(reasons)
    if action == "reject_limit":
        return "Исчерпан лимит трёх возвратов на доработку"
    if action not in ("return_for_revision", "reject_legal"):
        return comment

    actions = []
    if article.status == "under_review":
        actions.append("review")
    if article.proofreading_result == "revision" and action == "return_for_revision":
        actions.append("text_check")
    if article.legal_result in ("revision", "rejected"):
        actions.append("legal_check")

    history = db.article_history
    result = await connection.execute(
        select(history.c.comment).where(
            history.c.article_id == article.id,
            history.c.version == article.version,
            history.c.action.in_(actions),
            history.c.comment.is_not(None),
        ).order_by(history.c.id)
    )
    remarks = list(result.scalars().all())
    if action == "reject_legal":
        remarks.insert(0, "Выявлены неустранимые юридические нарушения")
    if comment:
        remarks.append(comment)
    return "; ".join(remarks)


async def perform_action(article_id, action, role, actor, data):
    async with db.engine.begin() as connection:
        article = await read_article(connection, article_id, lock=True)
        changes = Article(article).apply(action, role, data)
        result = await connection.execute(
            db.articles.update().where(db.articles.c.id == article_id)
            .values(**changes).returning(db.articles)
        )
        updated = result.one()
        comment = await action_comment(connection, article, action, data.comment)
        await db.add_history(connection, updated, action, article.status, role, actor, comment)
        return updated


async def get_history(article_id):
    history = db.article_history
    async with db.engine.connect() as connection:
        await read_article(connection, article_id)
        result = await connection.execute(
            select(history).where(history.c.article_id == article_id).order_by(history.c.id)
        )
        return result.all()


def date_boundary(value, end=False):
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    return datetime.combine(value, time.max if end else time.min, tzinfo=UTC)


async def list_articles(status, author, created_from, created_to, limit, offset):
    articles = db.articles
    conditions = []
    if status:
        conditions.append(articles.c.status.in_(status))
    if author:
        conditions.append(articles.c.author == author)
    start = date_boundary(created_from) if created_from else None
    end = date_boundary(created_to, end=True) if created_to else None
    if start and end:
        require(start <= end, "created_from не может быть позже created_to")
    if start:
        conditions.append(articles.c.created_at >= start)
    if end:
        conditions.append(articles.c.created_at <= end)

    count = select(func.count()).select_from(articles).where(*conditions)
    query = (
        select(articles).where(*conditions)
        .order_by(articles.c.created_at.desc(), articles.c.number.desc())
        .limit(limit).offset(offset)
    )
    async with db.engine.connect() as connection:
        total = await connection.scalar(count)
        result = await connection.execute(query)
        return {"items": result.all(), "total": total}
