from alembic import context
from app import models
from app.config import database_path
from app.database import make_engine
from app.lock import exclusive

with exclusive(context.config.attributes.get("path", database_path())):
    engine = make_engine(context.config.attributes.get("path", database_path()))
    try:
        with engine.connect().execution_options(write=True) as connection:
            context.configure(
                connection=connection,
                target_metadata=models.Base.metadata,
                render_as_batch=True,
                transactional_ddl=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
