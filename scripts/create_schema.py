import asyncio

from app import db


async def create_schema():
    try:
        async with db.engine.begin() as connection:
            await connection.run_sync(db.metadata.create_all)

            await connection.exec_driver_sql("""
                CREATE OR REPLACE FUNCTION protect_article_history()
                RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'Записи истории нельзя изменять или удалять';
                END;
                $$
            """)
            await connection.exec_driver_sql("""
                CREATE OR REPLACE TRIGGER protect_history_changes
                BEFORE UPDATE OR DELETE OR TRUNCATE ON article_history
                FOR EACH STATEMENT EXECUTE FUNCTION protect_article_history()
            """)
    finally:
        await db.engine.dispose()


if __name__ == "__main__":
    asyncio.run(create_schema())
