from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

# Opening a connection is slow, so keep a few. Give up on a query after five seconds.
pool = ConnectionPool(
    settings.database_url,
    kwargs={"row_factory": dict_row, "options": "-c statement_timeout=5000"},
    min_size=1,
    max_size=10,
    timeout=5,
    open=False,
)
