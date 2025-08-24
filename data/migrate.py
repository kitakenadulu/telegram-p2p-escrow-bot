"""Database migration and initialization."""

import sqlite3
import json
from pathlib import Path
from typing import Optional
from utils.env import Config
from data.models import get_all_tables, get_all_indexes

def init_database(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Initialize database with all tables and indexes."""
    if db_path is None:
        db_path = Config.DB_PATH
    
    # Ensure directory exists
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    
    # Connect to database
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row  # Enable dict-like access
    
    # Enable foreign keys
    conn.execute("PRAGMA foreign_keys = ON")
    
    # Create tables
    for table_sql in get_all_tables():
        conn.execute(table_sql)
    
    # Create indexes
    for index_sql in get_all_indexes():
        conn.execute(index_sql)
    
    # Commit changes
    conn.commit()
    
    return conn

def get_connection() -> sqlite3.Connection:
    """Get database connection."""
    conn = sqlite3.connect(Config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def execute_query(query: str, params: tuple = ()) -> list:
    """Execute a query and return results."""
    conn = get_connection()
    try:
        cursor = conn.execute(query, params)
        return cursor.fetchall()
    finally:
        conn.close()

def execute_update(query: str, params: tuple = ()) -> int:
    """Execute an update query and return affected rows."""
    conn = get_connection()
    try:
        cursor = conn.execute(query, params)
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()

def execute_insert(query: str, params: tuple = ()) -> int:
    """Execute an insert query and return the last row ID."""
    conn = get_connection()
    try:
        cursor = conn.execute(query, params)
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()

def dict_from_row(row: sqlite3.Row) -> dict:
    """Convert sqlite3.Row to dict."""
    return dict(row) if row else {}

def json_serialize(obj) -> str:
    """Serialize object to JSON string."""
    if hasattr(obj, 'isoformat'):  # datetime objects
        return obj.isoformat()
    elif hasattr(obj, 'value'):  # enum objects
        return obj.value
    else:
        return str(obj)

def json_deserialize(json_str: str):
    """Deserialize JSON string to object."""
    if not json_str:
        return None
    return json.loads(json_str)

if __name__ == "__main__":
    """Run database initialization."""
    print("Initializing database...")
    conn = init_database()
    print(f"Database initialized successfully at {Config.DB_PATH}")
    conn.close()
