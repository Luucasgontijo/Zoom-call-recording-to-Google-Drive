"""Logging configuration and setup."""

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional

import colorlog

from ..config import config


def setup_logging(log_level: Optional[str] = None, log_dir: Optional[Path] = None) -> logging.Logger:
    """Set up comprehensive logging configuration."""
    
    # Get configuration
    level = log_level or config.log_level
    log_directory = log_dir or (Path(__file__).parent.parent.parent / "logs")
    
    # Ensure log directory exists
    log_directory.mkdir(parents=True, exist_ok=True)
    
    # Configure log level
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    
    # Create root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    
    # Clear any existing handlers
    root_logger.handlers.clear()
    
    # Create formatters
    detailed_formatter = logging.Formatter(
        config.logging.format,
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Console formatter with colors
    console_formatter = colorlog.ColoredFormatter(
        '%(log_color)s%(levelname)-8s%(reset)s | %(cyan)s%(name)-20s%(reset)s | %(message)s',
        datefmt='%H:%M:%S',
        reset=True,
        log_colors={
            'DEBUG': 'cyan',
            'INFO': 'green',
            'WARNING': 'yellow',
            'ERROR': 'red',
            'CRITICAL': 'red,bg_white',
        }
    )
    
    # Console handler
    if config.logging.console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)
    
    # Main log file handler (rotating)
    main_log_file = log_directory / "migration.log"
    main_handler = logging.handlers.RotatingFileHandler(
        main_log_file,
        maxBytes=config.logging.max_file_size_mb * 1024 * 1024,
        backupCount=config.logging.backup_count
    )
    main_handler.setLevel(numeric_level)
    main_handler.setFormatter(detailed_formatter)
    root_logger.addHandler(main_handler)
    
    # Error log file handler (errors only)
    error_log_file = log_directory / "error.log"
    error_handler = logging.handlers.RotatingFileHandler(
        error_log_file,
        maxBytes=config.logging.max_file_size_mb * 1024 * 1024,
        backupCount=config.logging.backup_count
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(detailed_formatter)
    root_logger.addHandler(error_handler)
    
    # Debug log file handler (debug and above)
    debug_log_file = log_directory / "debug.log"
    debug_handler = logging.handlers.RotatingFileHandler(
        debug_log_file,
        maxBytes=config.logging.max_file_size_mb * 1024 * 1024,
        backupCount=3  # Keep fewer debug logs
    )
    debug_handler.setLevel(logging.DEBUG)
    debug_handler.setFormatter(detailed_formatter)
    root_logger.addHandler(debug_handler)
    
    # Suppress overly verbose third-party logs
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    logging.getLogger('google').setLevel(logging.WARNING)
    logging.getLogger('googleapiclient').setLevel(logging.WARNING)
    
    # Create main application logger
    app_logger = logging.getLogger('zoom_migration')
    app_logger.info(f"Logging initialized with level {level}")
    app_logger.info(f"Log files: {log_directory}")
    
    return app_logger


class DatabaseLogHandler(logging.Handler):
    """Custom log handler that writes to database."""
    
    def __init__(self):
        super().__init__()
        self.setLevel(logging.INFO)
    
    def emit(self, record):
        """Emit a log record to the database."""
        try:
            from ..database import log_repo
            
            # Extract context from record
            component = getattr(record, 'component', record.name)
            recording_id = getattr(record, 'recording_id', None)
            file_id = getattr(record, 'file_id', None)
            user_id = getattr(record, 'user_id', None)
            context_data = getattr(record, 'context_data', None)
            
            # Get exception trace if available
            exception_trace = None
            if record.exc_info:
                import traceback
                exception_trace = ''.join(traceback.format_exception(*record.exc_info))
            
            # Store in database
            log_repo.create_log(
                level=record.levelname,
                message=record.getMessage(),
                component=component,
                recording_id=recording_id,
                file_id=file_id,
                user_id=user_id,
                context_data=context_data,
                exception_trace=exception_trace
            )
            
        except Exception:
            # Don't let logging errors break the application
            pass


def get_logger(name: str) -> logging.Logger:
    """Get a logger with the specified name."""
    return logging.getLogger(name)


def add_database_logging():
    """Add database logging handler to root logger."""
    try:
        db_handler = DatabaseLogHandler()
        logging.getLogger().addHandler(db_handler)
        logging.getLogger('zoom_migration').debug("Database logging enabled")
    except Exception as e:
        logging.getLogger('zoom_migration').warning(f"Failed to enable database logging: {e}")


class LogContext:
    """Context manager for adding structured context to log records."""
    
    def __init__(self, logger: logging.Logger, **context):
        self.logger = logger
        self.context = context
        self.old_factory = None
    
    def __enter__(self):
        self.old_factory = logging.getLogRecordFactory()
        
        def record_factory(*args, **kwargs):
            record = self.old_factory(*args, **kwargs)
            for key, value in self.context.items():
                setattr(record, key, value)
            return record
        
        logging.setLogRecordFactory(record_factory)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        logging.setLogRecordFactory(self.old_factory)