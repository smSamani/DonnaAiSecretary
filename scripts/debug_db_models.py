#!/usr/bin/env python3
import sys
from pathlib import Path

# Ensure app is in path
sys.path.insert(0, str(Path(__file__).parent.parent))

def main():
    try:
        import sqlalchemy
    except ImportError:
        print("SQLAlchemy not available. Skipping model metadata print.")
        return
        
    try:
        from app.db.models import Base
    except Exception as e:
        print(f"Error importing models: {e}")
        return

    tables = list(Base.metadata.tables.keys())
    print("Database models successfully imported.")
    print("Detected tables:")
    for t in tables:
        print(f" - {t}")
        
    required_tables = [
        "jobs", "job_aliases", "contacts", "job_events", 
        "reminders", "raw_inputs", "job_chunks", 
        "conversation_timeline", "durable_action_history"
    ]
    
    missing = [t for t in required_tables if t not in tables]
    if missing:
        print(f"WARNING: Missing required tables: {missing}")
    else:
        print("All required tables are present in metadata.")

if __name__ == "__main__":
    main()
