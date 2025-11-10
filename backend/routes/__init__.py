from .auth import auth_bp
from .users import users_bp
from .exams import exams_bp
from .monitoring import monitoring_bp
from .admin import admin_bp
from .incidents import incidents_bp

__all__ = ['auth_bp', 'users_bp', 'exams_bp', 'monitoring_bp', 'admin_bp', 'incidents_bp']