import uuid
from datetime import datetime, timedelta
from flask_sqlalchemy import SQLAlchemy

from backend.app import db

class ExamSession(db.Model):
    """Exam session model for managing active examinations"""

    __tablename__ = 'exam_sessions'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False, index=True)
    exam_id = db.Column(db.String(100), nullable=False)
    exam_title = db.Column(db.String(200), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    end_time = db.Column(db.DateTime)
    duration_minutes = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default='active', nullable=False, index=True)
    webcam_enabled = db.Column(db.Boolean, default=True, nullable=False)
    monitoring_active = db.Column(db.Boolean, default=True, nullable=False)
    termination_reason = db.Column(db.String(200))
    face_verified_at = db.Column(db.DateTime)
    last_activity = db.Column(db.DateTime, default=datetime.utcnow)
    frames_processed = db.Column(db.Integer, default=0)
    verification_score = db.Column(db.Float)  # Average face verification score
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    incidents = db.relationship('Incident', backref='session', lazy='dynamic', cascade='all, delete-orphan')

    def __init__(self, **kwargs):
        super(ExamSession, self).__init__(**kwargs)
        if self.start_time and self.duration_minutes:
            self.end_time = self.start_time + timedelta(minutes=self.duration_minutes)

    def is_active(self):
        """Check if the exam session is currently active"""
        if self.status != 'active':
            return False
        if self.end_time and datetime.utcnow() > self.end_time:
            return False
        return True

    def is_expired(self):
        """Check if the exam session has expired"""
        return self.end_time and datetime.utcnow() > self.end_time

    def get_remaining_time(self):
        """Get remaining time in seconds"""
        if not self.end_time:
            return None
        remaining = self.end_time - datetime.utcnow()
        return max(0, int(remaining.total_seconds()))

    def extend_time(self, additional_minutes):
        """Extend the exam duration"""
        if self.end_time:
            self.end_time += timedelta(minutes=additional_minutes)
        else:
            self.end_time = datetime.utcnow() + timedelta(minutes=additional_minutes)
        self.duration_minutes += additional_minutes
        self.updated_at = datetime.utcnow()

    def terminate(self, reason='Manual termination'):
        """Terminate the exam session"""
        self.status = 'terminated'
        self.termination_reason = reason
        self.monitoring_active = False
        self.updated_at = datetime.utcnow()

    def complete(self):
        """Mark the exam session as completed"""
        self.status = 'completed'
        self.monitoring_active = False
        self.end_time = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def update_activity(self):
        """Update the last activity timestamp"""
        self.last_activity = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def increment_frame_count(self):
        """Increment the processed frame counter"""
        self.frames_processed += 1
        self.updated_at = datetime.utcnow()

    def get_incident_count(self):
        """Get the total number of incidents for this session"""
        return self.incidents.count()

    def get_incident_count_by_type(self, incident_type):
        """Get incident count by type"""
        return self.incidents.filter_by(type=incident_type).count()

    def get_severity_distribution(self):
        """Get distribution of incidents by severity"""
        distribution = {
            'low': 0,
            'medium': 0,
            'high': 0,
            'critical': 0
        }

        for incident in self.incidents:
            if incident.severity in distribution:
                distribution[incident.severity] += 1

        return distribution

    def update_verification_score(self, score):
        """Update the average face verification score"""
        if self.verification_score is None:
            self.verification_score = score
        else:
            # Calculate running average
            self.verification_score = (self.verification_score + score) / 2
        self.updated_at = datetime.utcnow()

    def get_session_duration(self):
        """Get the actual duration of the session in minutes"""
        end = self.end_time or datetime.utcnow()
        return int((end - self.start_time).total_seconds() / 60)

    def to_dict(self, include_stats=False):
        """Convert exam session to dictionary representation"""
        data = {
            'id': self.id,
            'user_id': self.user_id,
            'exam_id': self.exam_id,
            'exam_title': self.exam_title,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'duration_minutes': self.duration_minutes,
            'status': self.status,
            'webcam_enabled': self.webcam_enabled,
            'monitoring_active': self.monitoring_active,
            'termination_reason': self.termination_reason,
            'face_verified_at': self.face_verified_at.isoformat() if self.face_verified_at else None,
            'last_activity': self.last_activity.isoformat(),
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }

        if include_stats:
            data.update({
                'frames_processed': self.frames_processed,
                'verification_score': self.verification_score,
                'incident_count': self.get_incident_count(),
                'remaining_time': self.get_remaining_time(),
                'is_active': self.is_active(),
                'is_expired': self.is_expired(),
                'severity_distribution': self.get_severity_distribution()
            })

        return data

    @staticmethod
    def find_active_sessions():
        """Find all currently active exam sessions"""
        return ExamSession.query.filter_by(status='active').all()

    @staticmethod
    def find_by_user(user_id):
        """Find exam sessions for a specific user"""
        return ExamSession.query.filter_by(user_id=user_id).order_by(ExamSession.created_at.desc()).all()

    @staticmethod
    def cleanup_expired_sessions():
        """Mark expired sessions as completed"""
        expired = ExamSession.query.filter(
            ExamSession.status == 'active',
            ExamSession.end_time < datetime.utcnow()
        ).all()

        for session in expired:
            session.complete()

        db.session.commit()
        return len(expired)

    def __repr__(self):
        return f'<ExamSession {self.id} for User {self.user_id}>'