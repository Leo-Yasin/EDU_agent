"""Additive, idempotent upgrade for existing knowledge-base databases."""
from sqlalchemy import inspect, text


def ensure_knowledge_storage_schema(engine):
    with engine.begin() as connection:
        inspector = inspect(connection)
        if not inspector.has_table('knowledge_bases'):
            return
        columns = {column['name'] for column in inspector.get_columns('knowledge_bases')}
        if 'vector_collection' not in columns:
            optional = 'IF NOT EXISTS ' if engine.dialect.name == 'postgresql' else ''
            connection.execute(text(f'ALTER TABLE knowledge_bases ADD COLUMN {optional}vector_collection VARCHAR(255)'))
        connection.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_knowledge_bases_vector_collection '
                                'ON knowledge_bases (vector_collection)'))
