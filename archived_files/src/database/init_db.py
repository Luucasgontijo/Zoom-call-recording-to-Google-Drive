"""Database initialization script."""

import logging
import sys
from pathlib import Path

# Add parent directory to path to import modules
sys.path.append(str(Path(__file__).parent.parent))

from config import config
from database.models import Base
from database.operations import db_manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def init_database():
    """Initialize the database with tables."""
    try:
        logger.info(f"Initializing database at: {config.database_url}")
        
        # Create all tables
        db_manager.create_tables()
        
        logger.info("Database initialization completed successfully")
        
        # Test database connection
        with db_manager.get_session() as session:
            session.execute("SELECT 1")
            logger.info("Database connection test successful")
            
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        sys.exit(1)


def reset_database():
    """Reset the database by dropping and recreating all tables."""
    try:
        logger.warning("Resetting database - this will delete all data!")
        
        # Drop all tables
        db_manager.drop_tables()
        logger.info("All tables dropped")
        
        # Recreate tables
        db_manager.create_tables()
        logger.info("All tables recreated")
        
        logger.info("Database reset completed successfully")
        
    except Exception as e:
        logger.error(f"Database reset failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Database initialization script")
    parser.add_argument("--reset", action="store_true", help="Reset database (drop and recreate all tables)")
    
    args = parser.parse_args()
    
    if args.reset:
        confirm = input("Are you sure you want to reset the database? This will delete all data! (yes/no): ")
        if confirm.lower() == 'yes':
            reset_database()
        else:
            logger.info("Database reset cancelled")
    else:
        init_database()