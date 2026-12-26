"""Generate a local-only database password, without overwriting an existing one."""
from pathlib import Path
import secrets

ENV_PATH = Path(__file__).resolve().parents[2] / ".env.ticket"

def main():
    try:
        with ENV_PATH.open("x", encoding="ascii") as f:
            f.write("TICKET_DB_PASSWORD=" + secrets.token_hex(24) + "\n")
        print("Created .env.ticket (keep it private).")
    except FileExistsError:
        print("Existing .env.ticket preserved.")

if __name__ == "__main__":
    main()
