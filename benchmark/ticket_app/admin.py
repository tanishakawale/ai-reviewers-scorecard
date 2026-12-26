"""Create a synthetic admin without storing plaintext passwords."""
from getpass import getpass
from uuid import uuid4
from .contracts import Credentials
from .db import connect
from .security import hash_password

def main():
    creds = Credentials(email=input("Synthetic admin email: "), password=getpass("Admin password (12+ characters): "))
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO users(id,email,password_hash,role) VALUES (%s,%s,%s,'admin') "
            "ON CONFLICT(email) DO NOTHING RETURNING id",
            (uuid4(), creds.email, hash_password(creds.password)),
        ).fetchone()
    if not row:
        raise SystemExit("Email already registered; existing account was not changed.")
    print("Synthetic admin created.")

if __name__ == "__main__":
    main()
