import uuid
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from backend.app import db

class User(UserMixin, db.Model):
    """User model for storing student and admin information"""

    __tablename__ = 'users'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    student_id = db.Column(db.String(50), unique=True, nullable=False, index=True)
    face_encodings = db.Column(db.JSON, nullable=False)  # Array of face encoding vectors
    face_image_path = db.Column(db.String(500))
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    email_verified = db.Column(db.Boolean, default=False, nullable=False)
    last_login = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    exam_sessions = db.relationship('ExamSession', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    incidents = db.relationship('Incident', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    resolved_incidents = db.relationship('Incident', foreign_keys='Incident.resolved_by', backref='resolver', lazy='dynamic')

    def __init__(self, **kwargs):
        super(User, self).__init__(**kwargs)
        if self.face_encodings is None:
            self.face_encodings = []

    def set_password(self, password):
        """Hash and set the user password"""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        """Check if the provided password matches the stored hash"""
        return check_password_hash(self.password_hash, password)

    def add_face_encoding(self, encoding):
        """Add a face encoding to the user's face encodings"""
        if self.face_encodings is None:
            self.face_encodings = []
        self.face_encodings.append(encoding.tolist() if hasattr(encoding, 'tolist') else encoding)
        self.updated_at = datetime.utcnow()

    def clear_face_encodings(self):
        """Clear all face encodings for the user"""
        self.face_encodings = []
        self.face_image_path = None
        self.updated_at = datetime.utcnow()

    def get_active_exam_session(self):
        """Get the currently active exam session for the user"""
        return self.exam_sessions.filter_by(status='active').first()

    def get_incident_count(self, session_id=None):
        """Get the number of incidents for the user (optionally filtered by session)"""
        query = self.incidents
        if session_id:
            query = query.filter_by(session_id=session_id)
        return query.count()

    def to_dict(self, include_sensitive=False):
        """Convert user to dictionary representation"""
        data = {
            'id': self.id,
            'name': self.name,
            'email': self.email,
            'student_id': self.student_id,
            'is_admin': self.is_admin,
            'is_active': self.is_active,
            'email_verified': self.email_verified,
            'last_login': self.last_login.isoformat() if self.last_login else None,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }

        if include_sensitive:
            data.update({
                'face_encodings': self.face_encodings,
                'face_image_path': self.face_image_path
            })

        return data

    def update_last_login(self):
        """Update the last login timestamp"""
        self.last_login = datetime.utcnow()
        db.session.commit()

    @staticmethod
    def find_by_email(email):
        """Find user by email address"""
        return User.query.filter_by(email=email).first()

    @staticmethod
    def find_by_student_id(student_id):
        """Find user by student ID"""
        return User.query.filter_by(student_id=student_id).first()

    @staticmethod
    def find_admins():
        """Find all admin users"""
        return User.query.filter_by(is_admin=True, is_active=True).all()

    def __repr__(self):
        return f'<User {self.email}>'