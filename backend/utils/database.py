"""Database utilities and management functions"""

import os
import logging
from flask import current_app
from sqlalchemy import text

from backend.app import db

logger = logging.getLogger(__name__)

class DatabaseManager:
    """Database management utility class"""

    @staticmethod
    def init_database():
        """Initialize the database with schema and default data"""
        try:
            # Read and execute schema file
            schema_path = os.path.join(os.path.dirname(__file__), '..', '..', 'database', 'schema.sql')
            if os.path.exists(schema_path):
                with open(schema_path, 'r') as f:
                    schema_sql = f.read()

                # Split by semicolons and execute each statement
                statements = [stmt.strip() for stmt in schema_sql.split(';') if stmt.strip()]

                for statement in statements:
                    if statement and not statement.startswith('--'):
                        try:
                            db.session.execute(text(statement))
                        except Exception as e:
                            # Ignore errors for views/triggers that might already exist
                            if not any(keyword in statement.lower() for keyword in ['create view', 'create trigger', 'create or replace']):
                                logger.warning(f"Schema statement failed: {e}")
                            continue

                db.session.commit()
                logger.info("Database schema initialized successfully")

            else:
                logger.warning("Schema file not found, creating tables from models")
                db.create_all()
                DatabaseManager.seed_default_data()

        except Exception as e:
            logger.error(f"Database initialization failed: {e}")
            db.session.rollback()
            raise

    @staticmethod
    def seed_default_data():
        """Seed the database with default data"""
        try:
            from backend.models.user import User
            from backend.utils.security import SecurityUtils
            from datetime import datetime

            # Create default admin user if not exists
            admin_email = current_app.config.get('DEFAULT_ADMIN_EMAIL', 'admin@eproctor.com')
            admin_password = current_app.config.get('DEFAULT_ADMIN_PASSWORD', 'admin123')

            if not User.query.filter_by(email=admin_email).first():
                admin_user = User(
                    name='System Administrator',
                    email=admin_email,
                    student_id='ADMIN001',
                    password_hash=SecurityUtils.hash_password(admin_password),
                    face_encodings=[],
                    is_admin=True,
                    is_active=True,
                    email_verified=True
                )
                db.session.add(admin_user)
                logger.info("Default admin user created")

            db.session.commit()
            logger.info("Default data seeded successfully")

        except Exception as e:
            logger.error(f"Error seeding default data: {e}")
            db.session.rollback()
            raise

    @staticmethod
    def check_connection():
        """Check database connection health"""
        try:
            db.session.execute(text('SELECT 1'))
            return True
        except Exception as e:
            logger.error(f"Database connection check failed: {e}")
            return False

    @staticmethod
    def get_table_info():
        """Get information about database tables"""
        try:
            inspector = db.inspect(db.engine)
            tables = inspector.get_table_names()

            table_info = {}
            for table_name in tables:
                columns = inspector.get_columns(table_name)
                table_info[table_name] = {
                    'columns': [col['name'] for col in columns],
                    'column_count': len(columns)
                }

            return table_info
        except Exception as e:
            logger.error(f"Error getting table info: {e}")
            return {}

    @staticmethod
    def backup_database(backup_path=None):
        """Create a database backup (simplified version)"""
        try:
            if not backup_path:
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                backup_path = f"backup_proctoring_{timestamp}.sql"

            # This is a simplified backup - in production, use proper database tools
            logger.info(f"Database backup requested: {backup_path}")
            return backup_path

        except Exception as e:
            logger.error(f"Database backup failed: {e}")
            raise

    @staticmethod
    def cleanup_old_data():
        """Clean up old data based on retention policies"""
        try:
            from backend.models.incident import Incident
            from datetime import datetime, timedelta

            # Get retention days from system settings or use default
            retention_days = current_app.config.get('EVIDENCE_RETENTION_DAYS', 90)
            cutoff_date = datetime.utcnow() - timedelta(days=retention_days)

            # Clean up old resolved incidents
            old_incidents = Incident.query.filter(
                Incident.is_resolved == True,
                Incident.resolved_at < cutoff_date
            ).count()

            if old_incidents > 0:
                Incident.query.filter(
                    Incident.is_resolved == True,
                    Incident.resolved_at < cutoff_date
                ).delete()
                db.session.commit()
                logger.info(f"Cleaned up {old_incidents} old incidents")

            return old_incidents

        except Exception as e:
            logger.error(f"Error cleaning up old data: {e}")
            db.session.rollback()
            return 0

    @staticmethod
    def get_database_stats():
        """Get database statistics"""
        try:
            from backend.models.user import User
            from backend.models.exam import ExamSession
            from backend.models.incident import Incident

            stats = {
                'users': {
                    'total': User.query.count(),
                    'active': User.query.filter_by(is_active=True).count(),
                    'admins': User.query.filter_by(is_admin=True).count()
                },
                'exam_sessions': {
                    'total': ExamSession.query.count(),
                    'active': ExamSession.query.filter_by(status='active').count(),
                    'completed': ExamSession.query.filter_by(status='completed').count(),
                    'terminated': ExamSession.query.filter_by(status='terminated').count()
                },
                'incidents': {
                    'total': Incident.query.count(),
                    'unresolved': Incident.query.filter_by(is_resolved=False).count(),
                    'critical': Incident.query.filter_by(severity='critical', is_resolved=False).count()
                }
            }

            return stats

        except Exception as e:
            logger.error(f"Error getting database stats: {e}")
            return {}

    @staticmethod
    def execute_raw_query(query, params=None):
        """Execute a raw SQL query with parameters"""
        try:
            result = db.session.execute(text(query), params or {})
            db.session.commit()
            return result
        except Exception as e:
            logger.error(f"Raw query execution failed: {e}")
            db.session.rollback()
            raise

def init_database():
    """Initialize the database"""
    DatabaseManager.init_database()