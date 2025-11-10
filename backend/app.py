import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_cors import CORS
from flask_socketio import SocketIO
from flask_wtf.csrf import CSRFProtect

# Initialize extensions
db = SQLAlchemy()
login_manager = LoginManager()
socketio = SocketIO()
csrf = CSRFProtect()

def create_app(config_name=None):
    """Application factory function"""
    app = Flask(__name__)

    # Configuration
    if config_name is None:
        config_name = os.environ.get('FLASK_CONFIG', 'default')

    from config import config
    app.config.from_object(config[config_name])
    config[config_name].init_app(app)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    socketio.init_app(app, cors_allowed_origins=app.config['CORS_ORIGINS'],
                      async_mode=app.config['SOCKETIO_ASYNC_MODE'])
    csrf.init_app(app)
    CORS(app, origins=app.config['CORS_ORIGINS'])

    # Configure login manager
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.session_protection = 'strong'

    # Create upload directories if they don't exist
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'], 'evidence'), exist_ok=True)
    os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'], 'profiles'), exist_ok=True)

    # Register blueprints
    from backend.routes import auth_bp, users_bp, exams_bp, monitoring_bp, admin_bp, incidents_bp

    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(users_bp, url_prefix='/api/users')
    app.register_blueprint(exams_bp, url_prefix='/api/exams')
    app.register_blueprint(monitoring_bp, url_prefix='/api/monitoring')
    app.register_blueprint(admin_bp, url_prefix='/api/admin')
    app.register_blueprint(incidents_bp, url_prefix='/api/incidents')

    # Register WebSocket events
    from backend.services.websocket_service import register_socketio_events
    register_socketio_events(socketio)

    # User loader for Flask-Login
    @login_manager.user_loader
    def load_user(user_id):
        from backend.models.user import User
        return User.query.get(user_id)

    # Error handlers
    @app.errorhandler(404)
    def not_found_error(error):
        return {'error': 'Resource not found'}, 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return {'error': 'Internal server error'}, 500

    @app.errorhandler(403)
    def forbidden_error(error):
        return {'error': 'Access forbidden'}, 403

    @app.errorhandler(401)
    def unauthorized_error(error):
        return {'error': 'Unauthorized access'}, 401

    # Health check endpoint
    @app.route('/health')
    def health_check():
        return {
            'status': 'healthy',
            'service': 'E-Proctoring System',
            'version': '1.0.0'
        }

    # CLI commands
    @app.cli.command()
    def init_db():
        """Initialize the database"""
        from backend.models.user import User
        from backend.models.exam import ExamSession
        from backend.models.incident import Incident
        from backend.utils.database import init_database

        init_database()
        print('Database initialized.')

    @app.cli.command()
    def create_admin():
        """Create an admin user"""
        from backend.models.user import User
        from backend.utils.security import SecurityUtils

        email = input('Enter admin email: ')
        password = input('Enter admin password: ')
        name = input('Enter admin name: ')

        if User.query.filter_by(email=email).first():
            print('Admin user already exists!')
            return

        admin = User(
            name=name,
            email=email,
            student_id=f'ADMIN_{email.split("@")[0].upper()}',
            password_hash=SecurityUtils.hash_password(password),
            is_admin=True,
            is_active=True
        )

        db.session.add(admin)
        db.session.commit()
        print(f'Admin user {email} created successfully!')

    return app


if __name__ == '__main__':
    app = create_app()
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)