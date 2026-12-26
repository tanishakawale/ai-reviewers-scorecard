"""All connections are dedicated to the synthetic loopback test database."""
import os
from .configure import ENV_PATH

def connect():
    import psycopg
    from psycopg.rows import dict_row
    password = os.getenv("TICKET_DB_PASSWORD")
    if not password and ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="ascii").splitlines():
            if line.startswith("TICKET_DB_PASSWORD="):
                password = line.split("=", 1)[1]
    if not password:
        raise RuntimeError("Run python -m benchmark.ticket_app.configure first.")
    return psycopg.connect(
        host="127.0.0.1", port=55433, dbname="ticket_benchmark",
        user="ticket_local", password=password, connect_timeout=5,
        options="-c statement_timeout=10000 -c lock_timeout=5000",
        row_factory=dict_row,
    )
