"""Work out which database columns hold personal data, by looking at a small sample.

Only SELECT is used, and no value from the database is kept or reported.
"""

from collections import Counter

from sqlalchemy import Column, MetaData, String, Table, create_engine, inspect, select

from veilo.engine import VeiloEngine
from veilo.models import ColumnReport

SAMPLE_ROWS = 200
MIN_SHARE = 0.3


def classify_column(
    engine: VeiloEngine, table: str, column: str, values: list[str]
) -> ColumnReport:
    """Decide what a column holds. Its name counts as context for every value in it."""
    hits = Counter(
        entity
        for value in values
        for entity in {d.entity for d in engine.detect(value, context=[column])}
    )
    shares = {entity: round(count / len(values), 4) for entity, count in hits.most_common()}
    best = next(iter(shares), None)
    return ColumnReport(
        table=table,
        column=column,
        sampled=len(values),
        entity=best if best is not None and shares[best] >= MIN_SHARE else None,
        shares=shares,
    )


def scan_database(engine: VeiloEngine, url: str) -> list[ColumnReport]:
    db = create_engine(url)
    try:
        reports = []
        with db.connect() as connection:
            for name in sorted(inspect(connection).get_table_names()):
                table = Table(name, MetaData(), autoload_with=connection)
                columns: list[Column[str]] = [
                    c for c in table.columns if isinstance(c.type, String)
                ]
                if not columns:
                    continue
                rows = connection.execute(select(*columns).limit(SAMPLE_ROWS)).all()
                for index, column in enumerate(columns):
                    values = [str(row[index]) for row in rows if row[index] is not None]
                    reports.append(classify_column(engine, name, column.name, values))
        return reports
    finally:
        db.dispose()
