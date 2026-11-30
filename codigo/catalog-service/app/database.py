import os

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://kanasta:kanasta@localhost:5432/catalog")

# Lab 5: one connection per request made the database the bottleneck and hid
# the effect of the load balancer. The pool is shared by both phases (before
# and after) so the only variable under test is the number of replicas.
pool = ConnectionPool(
    conninfo=DATABASE_URL,
    min_size=2,
    max_size=int(os.getenv("DB_POOL_MAX", "20")),
    kwargs={"row_factory": dict_row},
    open=True,
)


def get_connection():
    """Borrow a connection from the pool; return it when the `with` block ends."""
    return pool.connection()
