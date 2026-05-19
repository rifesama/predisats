#!/usr/bin/env python3
"""Marks a Telegram user as admin by their Telegram ID."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.base import SessionLocal
from models.user import User


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/add_admin.py <TELEGRAM_ID>")
        sys.exit(1)

    try:
        telegram_id = int(sys.argv[1])
    except ValueError:
        print("Error: TELEGRAM_ID must be an integer.")
        sys.exit(1)

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_id == telegram_id).first()
        if not user:
            user = User(telegram_id=telegram_id, first_name="Admin", is_admin=True)
            db.add(user)
            db.commit()
            print(f"✓ Admin user created: telegram_id={telegram_id}")
        else:
            user.is_admin = True
            db.commit()
            print(f"✓ User {telegram_id} ({user.first_name or user.username}) marked as admin.")
    finally:
        db.close()

    print("\nAlso add this ID to ADMIN_TELEGRAM_IDS in your .env file:")
    print(f"  ADMIN_TELEGRAM_IDS=[{telegram_id}]")


if __name__ == "__main__":
    main()
