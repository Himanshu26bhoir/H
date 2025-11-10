"""Helper utility functions for common operations"""

import os
import json
import uuid
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union
import hashlib

def generate_uuid() -> str:
    """Generate a UUID string"""
    return str(uuid.uuid4())

def generate_short_id(length: int = 8) -> str:
    """Generate a short random ID"""
    return secrets.token_urlsafe(length)[:length]

def format_datetime(dt: datetime, format_str: str = '%Y-%m-%d %H:%M:%S') -> str:
    """Format datetime to string"""
    if not dt:
        return ''
    return dt.strftime(format_str)

def parse_datetime(dt_str: str) -> Optional[datetime]:
    """Parse datetime string to datetime object"""
    try:
        if dt_str.endswith('Z'):
            dt_str = dt_str[:-1] + '+00:00'
        return datetime.fromisoformat(dt_str)
    except (ValueError, AttributeError):
        return None

def calculate_age(birth_date: datetime) -> int:
    """Calculate age from birth date"""
    today = datetime.utcnow()
    age = today.year - birth_date.year
    if today.month < birth_date.month or (today.month == birth_date.month and today.day < birth_date.day):
        age -= 1
    return age

def safe_json_loads(json_str: str, default: Any = None) -> Any:
    """Safely load JSON string"""
    try:
        return json.loads(json_str)
    except (ValueError, TypeError):
        return default

def safe_json_dumps(obj: Any, default: str = '{}') -> str:
    """Safely dump object to JSON string"""
    try:
        return json.dumps(obj, default=str)
    except (ValueError, TypeError):
        return default

def hash_string(text: str, salt: str = '') -> str:
    """Hash string with optional salt"""
    text_with_salt = f"{text}{salt}"
    return hashlib.sha256(text_with_salt.encode()).hexdigest()

def mask_email(email: str) -> str:
    """Mask email address for privacy"""
    try:
        username, domain = email.split('@', 1)
        if len(username) <= 2:
            masked_username = '*' * len(username)
        else:
            masked_username = username[0] + '*' * (len(username) - 2) + username[-1]
        return f"{masked_username}@{domain}"
    except ValueError:
        return email

def mask_phone(phone: str) -> str:
    """Mask phone number for privacy"""
    if len(phone) <= 4:
        return '*' * len(phone)
    return phone[:2] + '*' * (len(phone) - 4) + phone[-2:]

def truncate_string(text: str, max_length: int = 50, suffix: str = '...') -> str:
    """Truncate string to maximum length"""
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix

def sanitize_filename(filename: str) -> str:
    """Sanitize filename for safe storage"""
    # Remove or replace dangerous characters
    dangerous_chars = '<>:"/\\|?*'
    for char in dangerous_chars:
        filename = filename.replace(char, '_')

    # Remove control characters
    filename = ''.join(char for char in filename if ord(char) >= 32)

    # Limit length
    if len(filename) > 255:
        name, ext = os.path.splitext(filename)
        filename = name[:255-len(ext)] + ext

    return filename.strip()

def format_file_size(size_bytes: int) -> str:
    """Format file size in human readable format"""
    if size_bytes == 0:
        return "0 B"

    size_names = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1

    return f"{size_bytes:.1f} {size_names[i]}"

def format_duration(seconds: int) -> str:
    """Format duration in human readable format"""
    if seconds < 60:
        return f"{seconds}s"
    elif seconds < 3600:
        minutes = seconds // 60
        remaining_seconds = seconds % 60
        return f"{minutes}m {remaining_seconds}s"
    else:
        hours = seconds // 3600
        remaining_minutes = (seconds % 3600) // 60
        return f"{hours}h {remaining_minutes}m"

def calculate_percentage(part: Union[int, float], total: Union[int, float]) -> float:
    """Calculate percentage safely"""
    if total == 0:
        return 0.0
    return round((part / total) * 100, 2)

def deep_merge_dicts(dict1: Dict[Any, Any], dict2: Dict[Any, Any]) -> Dict[Any, Any]:
    """Deep merge two dictionaries"""
    result = dict1.copy()
    for key, value in dict2.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge_dicts(result[key], value)
        else:
            result[key] = value
    return result

def flatten_dict(d: Dict[Any, Any], parent_key: str = '', sep: str = '.') -> Dict[Any, Any]:
    """Flatten nested dictionary"""
    items = []
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(flatten_dict(v, new_key, sep=sep).items())
        else:
            items.append((new_key, v))
    return dict(items)

def is_valid_json(json_str: str) -> bool:
    """Check if string is valid JSON"""
    try:
        json.loads(json_str)
        return True
    except (ValueError, TypeError):
        return False

def chunk_list(lst: List[Any], chunk_size: int) -> List[List[Any]]:
    """Split list into chunks"""
    return [lst[i:i + chunk_size] for i in range(0, len(lst), chunk_size)]

def retry_on_exception(max_retries: int = 3, delay: float = 1.0):
    """Decorator for retrying function calls on exception"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            import time
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    if attempt < max_retries:
                        time.sleep(delay)
                        delay *= 2  # Exponential backoff
                    else:
                        raise last_exception
        return wrapper
    return decorator

def cache_for(ttl_seconds: int = 300):
    """Simple in-memory cache decorator"""
    cache = {}

    def decorator(func):
        def wrapper(*args, **kwargs):
            # Create cache key
            cache_key = f"{func.__name__}_{hash(str(args) + str(kwargs))}"
            current_time = datetime.utcnow()

            # Check cache
            if cache_key in cache:
                cached_result, timestamp = cache[cache_key]
                if (current_time - timestamp).total_seconds() < ttl_seconds:
                    return cached_result

            # Execute function and cache result
            result = func(*args, **kwargs)
            cache[cache_key] = (result, current_time)

            return result
        return wrapper
    return decorator

def get_client_ip() -> str:
    """Get client IP address from Flask request"""
    from flask import request

    if request:
        # Check for forwarded IP
        if request.headers.get('X-Forwarded-For'):
            return request.headers.get('X-Forwarded-For').split(',')[0].strip()
        elif request.headers.get('X-Real-IP'):
            return request.headers.get('X-Real-IP')
        else:
            return request.remote_addr or 'unknown'
    return 'unknown'

def generate_pagination_dict(total_items: int, page: int, per_page: int,
                           max_page_links: int = 10) -> Dict[str, Any]:
    """Generate pagination information"""
    total_pages = (total_items + per_page - 1) // per_page

    pagination = {
        'total_items': total_items,
        'total_pages': total_pages,
        'current_page': page,
        'per_page': per_page,
        'has_prev': page > 1,
        'has_next': page < total_pages,
        'prev_num': page - 1 if page > 1 else None,
        'next_num': page + 1 if page < total_pages else None
    }

    # Generate page numbers for navigation
    if total_pages <= max_page_links:
        pagination['pages'] = list(range(1, total_pages + 1))
    else:
        half = max_page_links // 2
        start = max(1, page - half)
        end = min(total_pages, page + half)

        if start > 1:
            pages = [1, '...']
        else:
            pages = []

        pages.extend(range(start, end + 1))

        if end < total_pages:
            pages.extend(['...', total_pages])

        pagination['pages'] = pages

    return pagination

def validate_pagination_args(page: Any = 1, per_page: Any = 20,
                           max_per_page: int = 100) -> tuple[int, int]:
    """Validate and normalize pagination arguments"""
    try:
        page = max(1, int(page) if page else 1)
        per_page = max(1, min(max_per_page, int(per_page) if per_page else 20))
        return page, per_page
    except (ValueError, TypeError):
        return 1, 20

def clean_dict_keys(data: Dict[str, Any], remove_empty: bool = True,
                   remove_null: bool = True, convert_to_snake_case: bool = False) -> Dict[str, Any]:
    """Clean dictionary keys and values"""
    import re

    cleaned = {}
    for key, value in data.items():
        # Convert key to snake case if requested
        if convert_to_snake_case:
            # Convert camelCase/PascalCase to snake_case
            key = re.sub(r'(?<!^)(?=[A-Z])', '_', key).lower()

        # Skip empty values if requested
        if remove_empty and value in ['', [], {}]:
            continue

        # Skip null values if requested
        if remove_null and value is None:
            continue

        cleaned[key] = value

    return cleaned

def extract_domain_from_email(email: str) -> Optional[str]:
    """Extract domain from email address"""
    try:
        return email.split('@')[1].lower()
    except (IndexError, AttributeError):
        return None

def is_valid_url(url: str) -> bool:
    """Check if string is a valid URL"""
    import re
    url_pattern = re.compile(
        r'^https?://'  # http:// or https://
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain...
        r'localhost|'  # localhost...
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # ...or ip
        r'(?::\d+)?'  # optional port
        r'(?:/?|[/?]\S+)$', re.IGNORECASE)
    return url_pattern.match(url) is not None

def generate_color_palette(base_color: str, count: int) -> List[str]:
    """Generate a color palette based on a base color"""
    try:
        # Simple color variation algorithm
        colors = []
        base_rgb = tuple(int(base_color[i:i+2], 16) for i in (1, 3, 5))

        for i in range(count):
            # Vary the RGB values
            factor = 1 + (i * 0.1)
            r = min(255, int(base_rgb[0] * factor))
            g = min(255, int(base_rgb[1] * factor))
            b = min(255, int(base_rgb[2] * factor))

            color = f'#{r:02x}{g:02x}{b:02x}'
            colors.append(color)

        return colors
    except (ValueError, IndexError):
        # Fallback to predefined colors
        fallback_colors = ['#FF6B6B', '#4ECDC4', '#45B7D1', '#96CEB4', '#FECA57', '#48C9B0']
        return fallback_colors[:count]