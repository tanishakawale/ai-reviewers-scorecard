"""Initialize only the designated synthetic database."""
from pathlib import Path
from .db import connect

def main():
    with connect() as conn:
        conn.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
    print("Ticket benchmark schema initialized.")

if __name__ == "__main__":
    main()
