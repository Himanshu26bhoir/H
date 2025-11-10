"""Security utilities for authentication and data protection"""

import secrets
import hashlib
import hmac
import jwt
import re
from datetime import datetime, timedelta
from functools import wraps
from flask import current_app, request, jsonify

from werkzeug.security import generate_password_hash, check_password_hash

class SecurityUtils:
    """Security utility class for various security operations"""

    @staticmethod
    def generate_secure_token(length=32):
        """Generate a cryptographically secure random token"""
        return secrets.token_urlsafe(length)

    @staticmethod
    def hash_password(password):
        """Hash a password using Werkzeug's secure hashing"""
        return generate_password_hash(password)

    @staticmethod
    def verify_password(password, password_hash):
        """Verify a password against its hash"""
        return check_password_hash(password_hash, password)

    @staticmethod
    def generate_jwt_token(user_id, user_email, is_admin=False, expires_in=None):
        """Generate a JWT token for authentication"""
        if expires_in is None:
            expires_in = current_app.config.get('JWT_ACCESS_TOKEN_EXPIRES', 900)

        payload = {
            'user_id': user_id,
            'email': user_email,
            'is_admin': is_admin,
            'exp': datetime.utcnow() + timedelta(seconds=expires_in),
            'iat': datetime.utcnow(),
            'type': 'access'
        }

        return jwt.encode(
            payload,
            current_app.config.get('JWT_SECRET_KEY'),
            algorithm='HS256'
        )

    @staticmethod
    def verify_jwt_token(token):
        """Verify and decode a JWT token"""
        try:
            payload = jwt.decode(
                token,
                current_app.config.get('JWT_SECRET_KEY'),
                algorithms=['HS256']
            )
            return payload
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None

    @staticmethod
    def generate_refresh_token(user_id):
        """Generate a refresh token for token renewal"""
        payload = {
            'user_id': user_id,
            'exp': datetime.utcnow() + timedelta(days=7),
            'iat': datetime.utcnow(),
            'type': 'refresh'
        }

        return jwt.encode(
            payload,
            current_app.config.get('JWT_SECRET_KEY'),
            algorithm='HS256'
        )

    @staticmethod
    def hash_face_encoding(face_encoding):
        """Hash face encoding data for secure storage"""
        # Convert numpy array to string if needed
        encoding_str = str(face_encoding) if hasattr(face_encoding, '__iter__') else face_encoding
        return hashlib.sha256(encoding_str.encode()).hexdigest()

    @staticmethod
    def encrypt_sensitive_data(data, key=None):
        """Encrypt sensitive data (placeholder implementation)"""
        # In production, use proper encryption like AES
        if key is None:
            key = current_app.config.get('SECRET_KEY', 'default-key')

        return hmac.new(
            key.encode(),
            str(data).encode(),
            hashlib.sha256
        ).hexdigest()

    @staticmethod
    def validate_email(email):
        """Validate email format"""
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return re.match(pattern, email) is not None

    @staticmethod
    def validate_password_strength(password):
        """Validate password strength"""
        if len(password) < 8:
            return False, "Password must be at least 8 characters long"

        if not re.search(r'[A-Z]', password):
            return False, "Password must contain at least one uppercase letter"

        if not re.search(r'[a-z]', password):
            return False, "Password must contain at least one lowercase letter"

        if not re.search(r'\d', password):
            return False, "Password must contain at least one number"

        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            return False, "Password must contain at least one special character"

        return True, "Password is strong"

    @staticmethod
    def sanitize_input(input_string):
        """Sanitize user input to prevent XSS"""
        if not input_string:
            return ""

        # Basic XSS prevention
        dangerous_chars = {
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#x27;',
            '&': '&amp;'
        }

        sanitized = str(input_string)
        for char, replacement in dangerous_chars.items():
            sanitized = sanitized.replace(char, replacement)

        return sanitized

    @staticmethod
    def generate_csrf_token():
        """Generate a CSRF token"""
        return secrets.token_urlsafe(32)

    @staticmethod
    def verify_csrf_token(token, expected_token):
        """Verify CSRF token"""
        return hmac.compare_digest(token, expected_token)

    @staticmethod
    def rate_limit_identifier():
        """Generate identifier for rate limiting"""
        # Use IP address or user ID for rate limiting
        if request and hasattr(request, 'remote_addr'):
            return request.remote_addr
        return 'unknown'

    @staticmethod
    def log_security_event(event_type, details, user_id=None):
        """Log security events for auditing"""
        log_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'event_type': event_type,
            'details': details,
            'user_id': user_id,
            'ip_address': request.remote_addr if request else None,
            'user_agent': request.headers.get('User-Agent') if request else None
        }

        # In production, send to security monitoring system
        current_app.logger.info(f"Security Event: {log_data}")

    @staticmethod
    def check_ip_reputation(ip_address):
        """Check if IP address is suspicious (placeholder)"""
        # In production, integrate with IP reputation services
        suspicious_patterns = [
            'tor-exit',  # Tor exit nodes
            'proxy',     # Known proxies
            'malicious'  # Known malicious IPs
        ]

        return False  # Default to not blocking

    @staticmethod
    def is_safe_file(filename, allowed_extensions=None):
        """Check if uploaded file is safe"""
        if allowed_extensions is None:
            allowed_extensions = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'doc', 'docx'}

        # Check file extension
        if '.' not in filename:
            return False

        extension = filename.rsplit('.', 1)[1].lower()
        if extension not in allowed_extensions:
            return False

        # Check for dangerous patterns in filename
        dangerous_patterns = ['..', '/', '\\', '\0', '<', '>', ':', '"', '|', '?', '*']
        for pattern in dangerous_patterns:
            if pattern in filename:
                return False

        return True


def require_jwt(f):
    """Decorator to require JWT authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        token = None

        # Get token from header
        auth_header = request.headers.get('Authorization')
        if auth_header:
            try:
                token = auth_header.split(' ')[1]  # Bearer <token>
            except IndexError:
                return jsonify({'error': 'Invalid authorization header format'}), 401

        if not token:
            return jsonify({'error': 'Token is missing'}), 401

        # Verify token
        payload = SecurityUtils.verify_jwt_token(token)
        if not payload:
            return jsonify({'error': 'Invalid or expired token'}), 401

        # Add user info to request context
        request.current_user_id = payload.get('user_id')
        request.current_user_email = payload.get('email')
        request.current_user_is_admin = payload.get('is_admin', False)

        return f(*args, **kwargs)

    return decorated_function


def require_admin(f):
    """Decorator to require admin privileges"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not hasattr(request, 'current_user_is_admin') or not request.current_user_is_admin:
            return jsonify({'error': 'Admin privileges required'}), 403

        return f(*args, **kwargs)

    return decorated_function


def rate_limit(max_requests=100, window_seconds=3600):
    """Rate limiting decorator (simple implementation)"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # This is a simplified rate limit - in production use Redis or similar
            client_ip = SecurityUtils.rate_limit_identifier()

            # For now, just log the request
            SecurityUtils.log_security_event(
                'rate_limit_check',
                f'IP: {client_ip}, Endpoint: {request.endpoint}',
                getattr(request, 'current_user_id', None)
            )

            return f(*args, **kwargs)

        return decorated_function
    return decorator