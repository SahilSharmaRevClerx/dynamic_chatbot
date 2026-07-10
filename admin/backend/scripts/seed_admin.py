"""Create the first admin user. Usage: python scripts/seed_admin.py <email> <password>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth import hash_password
from app.database import SessionLocal
from app.models import AdminUser


def main() -> None:
    if len(sys.argv) != 3:
        print("Usage: python scripts/seed_admin.py <email> <password>")
        sys.exit(1)

    email, password = sys.argv[1].lower().strip(), sys.argv[2]
    with SessionLocal() as db:
        if db.query(AdminUser).filter(AdminUser.email == email).first():
            print(f"Admin user {email} already exists.")
            return
        db.add(AdminUser(email=email, password_hash=hash_password(password)))
        db.commit()
        print(f"Created admin user {email}.")


if __name__ == "__main__":
    main()
