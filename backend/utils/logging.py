"""Logging configuration and utilities"""

import os
import logging
import logging.handlers
import sys
from datetime import datetime
from typing import Dict, Any, Optional
from pathlib import Path

from flask import current_app

class ColoredFormatter(logging.Formatter):
    """Colored log formatter for console output"""

    COLORS = {
        'DEBUG': '\033[36m',    # Cyan
        'INFO': '\033[32m',     # Green
        'WARNING': '\033[33m',  # Yellow
        'ERROR': '\033[31m',    # Red
        'CRITICAL': '\033[35m', # Magenta
        'RESET': '\033[0m'      # Reset
    }

    def format(self, record):
        # Add color to level name
        if record.levelname in self.COLORS:
            record.levelname = f"{self.COLORS[record.levelname]}{record.levelname}{self.COLORS['RESET']}"

        return super().format(record(record))

class StructuredFormatter(logging.Formatter):
    """Structured JSON formatter for log parsing"""

    def format(self, record):
        import json

        log_entry = {
            'timestamp': datetime.utcnow().isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno
        }

        # Add exception info if present
        if record.exc_info:
            log_entry['exception'] = self.formatException(record.exc_info)

        # Add extra fields
        for key, value in record.__dict__.items():
            if key not in ['name', 'msg', 'args', 'levelname', 'levelno', 'pathname',
                          'filename', 'module', 'lineno', 'funcName', 'created',
                          'msecs', 'relativeCreated', 'thread', 'threadName',
                          'processName', 'process', 'getMessage', 'exc_info',
                          'exc_text', 'stack_info']:
                log_entry[key] = value

        return json.dumps(log_entry)

class ContextFilter(logging.Filter):
    """Add context information to log records"""

    def filter(self, record):
        # Add request context if available
        try:
            from flask import request, g
            if request:
                record.request_id = getattr(g, 'request_id', 'unknown')
                record.ip_address = request.remote_addr
                record.user_agent = request.headers.get('User-Agent', '')
                record.endpoint = request.endpoint
                record.method = request.method
        except (ImportError, RuntimeError):
            pass

        return True

def setup_logging(app=None):
    """Setup logging configuration"""
    if app is None:
        from flask import current_app as app

    # Determine log level
    log_level = getattr(app.config, 'LOG_LEVEL', 'INFO')
    log_to_stdout = getattr(app.config, 'LOG_TO_STDOUT', False)
    log_file = getattr(app.config, 'LOG_FILE', None)

    # Create logs directory
    logs_dir = Path('logs')
    logs_dir.mkdir(exist_ok=True)

    # Root logger configuration
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))

    # Clear existing handlers
    root_logger.handlers.clear()

    # Context filter
    context_filter = ContextFilter()

    # Console handler
    if log_to_stdout:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.DEBUG)

        # Use colored formatter for console
        console_formatter = ColoredFormatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        console_handler.setFormatter(console_formatter)
        console_handler.addFilter(context_filter)

        root_logger.addHandler(console_handler)

    # File handler for general logs
    if log_file or not log_to_stdout:
        log_file_path = log_file or logs_dir / 'proctoring.log'
        file_handler = logging.handlers.RotatingFileHandler(
            log_file_path,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5
        )
        file_handler.setLevel(logging.DEBUG)

        # Use structured formatter for files
        file_formatter = StructuredFormatter()
        file_handler.setFormatter(file_formatter)
        file_handler.addFilter(context_filter)

        root_logger.addHandler(file_handler)

    # Error file handler
    error_handler = logging.handlers.RotatingFileHandler(
        logs_dir / 'errors.log',
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5
    )
    error_handler.setLevel(logging.ERROR)

    error_formatter = StructuredFormatter()
    error_handler.setFormatter(error_formatter)
    error_handler.addFilter(context_filter)

    root_logger.addHandler(error_handler)

    # Security audit log
    security_handler = logging.handlers.RotatingFileHandler(
        logs_dir / 'security.log',
        maxBytes=5 * 1024 * 1024,  # 5MB
        backupCount=10
    )
    security_handler.setLevel(logging.INFO)

    security_formatter = logging.Formatter(
        '%(asctime)s - SECURITY - %(message)s'
    )
    security_handler.setFormatter(security_formatter)

    security_logger = logging.getLogger('security')
    security_logger.addHandler(security_handler)
    security_logger.propagate = False

    # Face recognition audit log
    face_handler = logging.handlers.RotatingFileHandler(
        logs_dir / 'face_recognition.log',
        maxBytes=5 * 1024 * 1024,  # 5MB
        backupCount=10
    )
    face_handler.setLevel(logging.INFO)

    face_formatter = logging.Formatter(
        '%(asctime)s - FACE_RECOGNITION - %(message)s'
    )
    face_handler.setFormatter(face_formatter)

    face_logger = logging.getLogger('face_recognition')
    face_logger.addHandler(face_handler)
    face_logger.propagate = False

    # WebSocket audit log
    websocket_handler = logging.handlers.RotatingFileHandler(
        logs_dir / 'websocket.log',
        maxBytes=5 * 1024 * 1024,  # 5MB
        backupCount=10
    )
    websocket_handler.setLevel(logging.INFO)

    websocket_formatter = logging.Formatter(
        '%(asctime)s - WEBSOCKET - %(message)s'
    )
    websocket_handler.setFormatter(websocket_formatter)

    websocket_logger = logging.getLogger('websocket')
    websocket_logger.addHandler(websocket_handler)
    websocket_logger.propagate = False

    # Suppress noisy loggers
    logging.getLogger('werkzeug').setLevel(logging.WARNING)
    logging.getLogger('socketio').setLevel(logging.WARNING)
    logging.getLogger('engineio').setLevel(logging.WARNING)

    app.logger.info("Logging configuration completed")

class SecurityLogger:
    """Security-specific logging utilities"""

    @staticmethod
    def log_authentication(event_type: str, details: Dict[str, Any], user_id: str = None):
        """Log authentication events"""
        security_logger = logging.getLogger('security')
        log_entry = {
            'event_type': event_type,
            'details': details,
            'user_id': user_id,
            'timestamp': datetime.utcnow().isoformat()
        }
        security_logger.info(f"AUTH: {log_entry}")

    @staticmethod
    def log_authorization(event_type: str, details: Dict[str, Any], user_id: str = None):
        """Log authorization events"""
        security_logger = logging.getLogger('security')
        log_entry = {
            'event_type': event_type,
            'details': details,
            'user_id': user_id,
            'timestamp': datetime.utcnow().isoformat()
        }
        security_logger.info(f"AUTHZ: {log_entry}")

    @staticmethod
    def log_data_access(resource_type: str, action: str, resource_id: str,
                       user_id: str = None, success: bool = True):
        """Log data access events"""
        security_logger = logging.getLogger('security')
        log_entry = {
            'resource_type': resource_type,
            'action': action,
            'resource_id': resource_id,
            'user_id': user_id,
            'success': success,
            'timestamp': datetime.utcnow().isoformat()
        }
        security_logger.info(f"DATA_ACCESS: {log_entry}")

    @staticmethod
    def log_security_incident(incident_type: str, severity: str, details: Dict[str, Any]):
        """Log security incidents"""
        security_logger = logging.getLogger('security')
        log_entry = {
            'incident_type': incident_type,
            'severity': severity,
            'details': details,
            'timestamp': datetime.utcnow().isoformat()
        }
        security_logger.warning(f"INCIDENT: {log_entry}")

class FaceRecognitionLogger:
    """Face recognition specific logging utilities"""

    @staticmethod
    def log_face_processing(user_id: str, session_id: str, operation: str,
                           result: Dict[str, Any]):
        """Log face processing operations"""
        face_logger = logging.getLogger('face_recognition')
        log_entry = {
            'user_id': user_id,
            'session_id': session_id,
            'operation': operation,
            'result': result,
            'timestamp': datetime.utcnow().isoformat()
        }
        face_logger.info(f"PROCESSING: {log_entry}")

    @staticmethod
    def log_face_verification(user_id: str, session_id: str, confidence: float,
                            verified: bool, faces_detected: int):
        """Log face verification attempts"""
        face_logger = logging.getLogger('face_recognition')
        log_entry = {
            'user_id': user_id,
            'session_id': session_id,
            'confidence': confidence,
            'verified': verified,
            'faces_detected': faces_detected,
            'timestamp': datetime.utcnow().isoformat()
        }
        face_logger.info(f"VERIFICATION: {log_entry}")

    @staticmethod
    def log_incident_detection(user_id: str, session_id: str, incident_type: str,
                             severity: str, confidence: float):
        """Log incident detection events"""
        face_logger = logging.getLogger('face_recognition')
        log_entry = {
            'user_id': user_id,
            'session_id': session_id,
            'incident_type': incident_type,
            'severity': severity,
            'confidence': confidence,
            'timestamp': datetime.utcnow().isoformat()
        }
        face_logger.warning(f"INCIDENT: {log_entry}")

class WebSocketLogger:
    """WebSocket specific logging utilities"""

    @staticmethod
    def log_connection(socket_id: str, user_id: str = None, event_type: str = 'connect'):
        """Log WebSocket connection events"""
        websocket_logger = logging.getLogger('websocket')
        log_entry = {
            'socket_id': socket_id,
            'user_id': user_id,
            'event_type': event_type,
            'timestamp': datetime.utcnow().isoformat()
        }
        websocket_logger.info(f"CONNECTION: {log_entry}")

    @staticmethod
    def log_message(socket_id: str, event_type: str, message_type: str,
                   data_size: int = 0):
        """Log WebSocket message events"""
        websocket_logger = logging.getLogger('websocket')
        log_entry = {
            'socket_id': socket_id,
            'event_type': event_type,
            'message_type': message_type,
            'data_size': data_size,
            'timestamp': datetime.utcnow().isoformat()
        }
        websocket_logger.info(f"MESSAGE: {log_entry}")

    @staticmethod
    def log_error(socket_id: str, error_type: str, error_message: str):
        """Log WebSocket error events"""
        websocket_logger = logging.getLogger('websocket')
        log_entry = {
            'socket_id': socket_id,
            'error_type': error_type,
            'error_message': error_message,
            'timestamp': datetime.utcnow().isoformat()
        }
        websocket_logger.error(f"ERROR: {log_entry}")

def get_log_stats() -> Dict[str, Any]:
    """Get logging statistics"""
    try:
        logs_dir = Path('logs')
        stats = {
            'log_files': {},
            'total_size_mb': 0,
            'latest_entries': {}
        }

        if logs_dir.exists():
            for log_file in logs_dir.glob('*.log'):
                file_size = log_file.stat().st_size
                stats['log_files'][log_file.name] = {
                    'size_mb': round(file_size / (1024 * 1024), 2),
                    'modified': datetime.fromtimestamp(log_file.stat().st_mtime).isoformat()
                }
                stats['total_size_mb'] += file_size / (1024 * 1024)

                # Get last few lines from each log file
                try:
                    with open(log_file, 'r') as f:
                        lines = f.readlines()
                        if lines:
                            stats['latest_entries'][log_file.name] = lines[-1].strip()
                except Exception:
                    pass

        stats['total_size_mb'] = round(stats['total_size_mb'], 2)
        return stats

    except Exception as e:
        return {'error': str(e)}

def cleanup_old_logs(days_to_keep: int = 30) -> int:
    """Clean up old log files"""
    try:
        logs_dir = Path('logs')
        if not logs_dir.exists():
            return 0

        cutoff_time = datetime.now().timestamp() - (days_to_keep * 24 * 60 * 60)
        deleted_count = 0

        for log_file in logs_dir.glob('*.log*'):
            if log_file.stat().st_mtime < cutoff_time:
                log_file.unlink()
                deleted_count += 1

        return deleted_count

    except Exception as e:
        logging.error(f"Error cleaning up old logs: {e}")
        return 0

def configure_logger_level(logger_name: str, level: str) -> bool:
    """Configure logger level dynamically"""
    try:
        logger = logging.getLogger(logger_name)
        logger.setLevel(getattr(logging, level.upper()))
        return True
    except Exception as e:
        logging.error(f"Error configuring logger level: {e}")
        return False

# Initialize default logging
def init_default_logging():
    """Initialize default logging configuration"""
    import logging

    # Basic configuration if no Flask app is available
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )

    # Create logs directory
    Path('logs').mkdir(exist_ok=True)