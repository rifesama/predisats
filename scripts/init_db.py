#!/usr/bin/env python3
"""Creates all database tables. Safe to run multiple times (CREATE IF NOT EXISTS)."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.base import Base, engine
import models  # noqa: F401 — registers all models with Base


def main():
    print("Creating database tables...")
    Base.metadata.create_all(bind=engine)
    print("Done. Tables created:")
    for table in Base.metadata.sorted_tables:
        print(f"  ✓ {table.name}")


if __name__ == "__main__":
    main()
