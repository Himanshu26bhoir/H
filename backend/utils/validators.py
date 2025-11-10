"""Input validation utilities"""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from backend.utils.security import SecurityUtils

class ValidationError(Exception):
    """Custom validation error"""
    def __init__(self, message, field=None):
        self.message = message
        self.field = field
        super().__init__(message)

class InputValidator:
    """Input validation utility class"""

    @staticmethod
    def validate_user_registration(data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate user registration data"""
        errors = {}

        # Validate name
        if not data.get('name'):
            errors['name'] = 'Name is required'
        elif len(data['name']) < 2 or len(data['name']) > 100:
            errors['name'] = 'Name must be between 2 and 100 characters'
        elif not re.match(r'^[a-zA-Z\s\-\'\.]+$', data['name']):
            errors['name'] = 'Name can only contain letters, spaces, hyphens, apostrophes, and periods'

        # Validate email
        if not data.get('email'):
            errors['email'] = 'Email is required'
        elif not SecurityUtils.validate_email(data['email']):
            errors['email'] = 'Invalid email format'
        elif len(data['email']) > 255:
            errors['email'] = 'Email must be less than 255 characters'

        # Validate password
        if not data.get('password'):
            errors['password'] = 'Password is required'
        else:
            is_strong, message = SecurityUtils.validate_password_strength(data['password'])
            if not is_strong:
                errors['password'] = message

        # Validate student_id
        if not data.get('student_id'):
            errors['student_id'] = 'Student ID is required'
        elif len(data['student_id']) < 3 or len(data['student_id']) > 50:
            errors['student_id'] = 'Student ID must be between 3 and 50 characters'
        elif not re.match(r'^[a-zA-Z0-9\-_]+$', data['student_id']):
            errors['student_id'] = 'Student ID can only contain letters, numbers, hyphens, and underscores'

        # Validate face images
        face_images = data.get('face_images', [])
        if not face_images or len(face_images) < 3:
            errors['face_images'] = 'At least 3 face images are required'
        elif len(face_images) > 5:
            errors['face_images'] = 'Maximum 5 face images allowed'
        else:
            # Validate each face image format
            for i, image in enumerate(face_images):
                if not InputValidator.validate_base64_image(image):
                    errors['face_images'] = f'Invalid face image format at index {i+1}'
                    break

        if errors:
            raise ValidationError('Validation failed', errors)

        return data

    @staticmethod
    def validate_login_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate login data"""
        errors = {}

        # Validate email
        if not data.get('email'):
            errors['email'] = 'Email is required'
        elif not SecurityUtils.validate_email(data['email']):
            errors['email'] = 'Invalid email format'

        # Validate password
        if not data.get('password'):
            errors['password'] = 'Password is required'

        if errors:
            raise ValidationError('Validation failed', errors)

        return data

    @staticmethod
    def validate_exam_session_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate exam session data"""
        errors = {}

        # Validate exam_id
        if not data.get('exam_id'):
            errors['exam_id'] = 'Exam ID is required'
        elif len(data['exam_id']) > 100:
            errors['exam_id'] = 'Exam ID must be less than 100 characters'

        # Validate exam_title
        if not data.get('exam_title'):
            errors['exam_title'] = 'Exam title is required'
        elif len(data['exam_title']) > 200:
            errors['exam_title'] = 'Exam title must be less than 200 characters'

        # Validate duration_minutes
        if not data.get('duration_minutes'):
            errors['duration_minutes'] = 'Duration is required'
        elif not isinstance(data['duration_minutes'], int):
            errors['duration_minutes'] = 'Duration must be a number'
        elif data['duration_minutes'] < 15 or data['duration_minutes'] > 240:
            errors['duration_minutes'] = 'Duration must be between 15 and 240 minutes'

        if errors:
            raise ValidationError('Validation failed', errors)

        return data

    @staticmethod
    def validate_face_verification_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate face verification data"""
        errors = {}

        # Validate session_id
        if not data.get('session_id'):
            errors['session_id'] = 'Session ID is required'
        elif not InputValidator.validate_uuid(data['session_id']):
            errors['session_id'] = 'Invalid session ID format'

        # Validate face_image
        if not data.get('face_image'):
            errors['face_image'] = 'Face image is required'
        elif not InputValidator.validate_base64_image(data['face_image']):
            errors['face_image'] = 'Invalid face image format'

        if errors:
            raise ValidationError('Validation failed', errors)

        return data

    @staticmethod
    def validate_incident_filter(data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate incident filter parameters"""
        errors = {}

        # Validate session_id if provided
        if data.get('session_id') and not InputValidator.validate_uuid(data['session_id']):
            errors['session_id'] = 'Invalid session ID format'

        # Validate severity if provided
        if data.get('severity'):
            valid_severities = ['low', 'medium', 'high', 'critical']
            if data['severity'] not in valid_severities:
                errors['severity'] = f'Invalid severity. Must be one of: {", ".join(valid_severities)}'

        # Validate date range if provided
        if data.get('start_date'):
            try:
                datetime.fromisoformat(data['start_date'].replace('Z', '+00:00'))
            except ValueError:
                errors['start_date'] = 'Invalid date format. Use ISO 8601 format'

        if data.get('end_date'):
            try:
                datetime.fromisoformat(data['end_date'].replace('Z', '+00:00'))
            except ValueError:
                errors['end_date'] = 'Invalid date format. Use ISO 8601 format'

        # Validate pagination
        if data.get('limit') is not None:
            try:
                limit = int(data['limit'])
                if limit < 1 or limit > 1000:
                    errors['limit'] = 'Limit must be between 1 and 1000'
            except ValueError:
                errors['limit'] = 'Limit must be a number'

        if data.get('offset') is not None:
            try:
                offset = int(data['offset'])
                if offset < 0:
                    errors['offset'] = 'Offset must be a non-negative number'
            except ValueError:
                errors['offset'] = 'Offset must be a number'

        if errors:
            raise ValidationError('Validation failed', errors)

        return data

    @staticmethod
    def validate_uuid(uuid_string: str) -> bool:
        """Validate UUID format"""
        uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        return bool(re.match(uuid_pattern, uuid_string, re.IGNORECASE))

    @staticmethod
    def validate_base64_image(data: str) -> bool:
        """Validate base64 image data"""
        if not isinstance(data, str):
            return False

        # Check base64 format
        if not data.startswith('data:image/'):
            return False

        # Extract the base64 part
        try:
            header, encoded = data.split(',', 1)
            if not header.startswith('data:image/'):
                return False

            # Check if it's a valid image type
            if not any(img_type in header for img_type in ['jpeg', 'jpg', 'png', 'gif']):
                return False

            # Try to decode base64
            import base64
            base64.b64decode(encoded)
            return True

        except (ValueError, IndexError):
            return False

    @staticmethod
    def sanitize_string(text: str, max_length: Optional[int] = None) -> str:
        """Sanitize and validate string input"""
        if not isinstance(text, str):
            return ""

        # Remove HTML tags and dangerous characters
        sanitized = SecurityUtils.sanitize_input(text.strip())

        if max_length and len(sanitized) > max_length:
            sanitized = sanitized[:max_length]

        return sanitized

    @staticmethod
    def validate_file_upload(file_data: Dict[str, Any], allowed_types: List[str] = None) -> Dict[str, Any]:
        """Validate uploaded file data"""
        if allowed_types is None:
            allowed_types = ['image/jpeg', 'image/png', 'image/gif']

        errors = {}

        # Check file data
        if not file_data.get('filename'):
            errors['filename'] = 'Filename is required'

        if not file_data.get('content_type'):
            errors['content_type'] = 'Content type is required'
        elif file_data['content_type'] not in allowed_types:
            errors['content_type'] = f'File type not allowed. Allowed types: {", ".join(allowed_types)}'

        if not file_data.get('content'):
            errors['content'] = 'File content is required'

        # Check file size (max 16MB)
        if file_data.get('size') and file_data['size'] > 16 * 1024 * 1024:
            errors['size'] = 'File size exceeds 16MB limit'

        if errors:
            raise ValidationError('File validation failed', errors)

        return file_data

    @staticmethod
    def validate_system_setting(data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate system setting data"""
        errors = {}

        # Validate setting_key
        if not data.get('setting_key'):
            errors['setting_key'] = 'Setting key is required'
        elif len(data['setting_key']) > 100:
            errors['setting_key'] = 'Setting key must be less than 100 characters'
        elif not re.match(r'^[a-z_][a-z0-9_]*$', data['setting_key']):
            errors['setting_key'] = 'Setting key must contain only lowercase letters, numbers, and underscores'

        # Validate setting_value
        if not data.get('setting_value'):
            errors['setting_value'] = 'Setting value is required'
        elif len(data['setting_value']) > 1000:
            errors['setting_value'] = 'Setting value must be less than 1000 characters'

        # Validate description
        if data.get('description') and len(data['description']) > 500:
            errors['description'] = 'Description must be less than 500 characters'

        if errors:
            raise ValidationError('Validation failed', errors)

        return data

    @staticmethod
    def validate_pagination_params(page: int = 1, per_page: int = 20) -> tuple[int, int]:
        """Validate and normalize pagination parameters"""
        page = max(1, int(page) if page else 1)
        per_page = max(1, min(100, int(per_page) if per_page else 20))

        return page, per_page

    @staticmethod
    def validate_json_structure(data: Any, required_fields: List[str]) -> bool:
        """Validate JSON structure has required fields"""
        if not isinstance(data, dict):
            return False

        for field in required_fields:
            if field not in data:
                return False

        return True