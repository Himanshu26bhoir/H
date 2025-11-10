import uuid
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

from backend.app import db

class Incident(db.Model):
    """Incident model for logging suspicious activities during exams"""

    __tablename__ = 'incidents'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = db.Column(db.String(36), db.ForeignKey('exam_sessions.id'), nullable=False, index=True)
    user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False, index=True)
    type = db.Column(db.String(50), nullable=False, index=True)
    severity = db.Column(db.String(20), nullable=False, index=True)
    confidence_score = db.Column(db.Numeric(5, 4))  # 0.0000 to 1.0000
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    evidence_image_path = db.Column(db.String(500))
    description = db.Column(db.Text)
    frame_data = db.Column(db.JSON)  # Additional frame analysis data
    system_info = db.Column(db.JSON)  # System state at incident time
    is_resolved = db.Column(db.Boolean, default=False, nullable=False, index=True)
    resolution_notes = db.Column(db.Text)
    resolved_by = db.Column(db.String(36), db.ForeignKey('users.id'))
    resolved_at = db.Column(db.DateTime)
    auto_resolved = db.Column(db.Boolean, default=False, nullable=False)
    false_positive = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Constants for incident types and severities
    TYPES = {
        'NO_FACE': 'no_face',
        'MULTIPLE_FACES': 'multiple_faces',
        'FACE_MISMATCH': 'face_mismatch',
        'FACE_OBSCURED': 'face_obscured',
        'LOOKING_AWAY': 'looking_away',
        'UNAUTHORIZED_OBJECT': 'unauthorized_object',
        'SUSPICIOUS_BEHAVIOR': 'suspicious_behavior',
        'CONNECTION_LOST': 'connection_lost',
        'SYSTEM_ERROR': 'system_error'
    }

    SEVERITIES = {
        'LOW': 'low',
        'MEDIUM': 'medium',
        'HIGH': 'high',
        'CRITICAL': 'critical'
    }

    def __init__(self, **kwargs):
        super(Incident, self).__init__(**kwargs)
        if self.type and self.type.upper() in self.TYPES:
            self.type = self.TYPES[self.type.upper()]
        if self.severity and self.severity.upper() in self.SEVERITIES:
            self.severity = self.SEVERITIES[self.severity.upper()]

    def resolve(self, resolved_by, resolution_notes=None, false_positive=False):
        """Mark the incident as resolved"""
        self.is_resolved = True
        self.resolved_by = resolved_by
        self.resolution_notes = resolution_notes
        self.false_positive = false_positive
        self.resolved_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def auto_resolve(self, reason='Automatically resolved'):
        """Auto-resolve the incident"""
        self.is_resolved = True
        self.auto_resolved = True
        self.resolution_notes = reason
        self.resolved_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def escalate_severity(self):
        """Escalate the incident severity"""
        severity_order = ['low', 'medium', 'high', 'critical']
        current_index = severity_order.index(self.severity) if self.severity in severity_order else 0
        if current_index < len(severity_order) - 1:
            self.severity = severity_order[current_index + 1]
            self.updated_at = datetime.utcnow()
            return True
        return False

    def get_time_since_creation(self):
        """Get time elapsed since incident creation in seconds"""
        return int((datetime.utcnow() - self.timestamp).total_seconds())

    def is_critical(self):
        """Check if incident is critical"""
        return self.severity == 'critical'

    def requires_immediate_action(self):
        """Check if incident requires immediate proctor action"""
        return self.severity in ['high', 'critical'] or self.type in ['multiple_faces', 'face_mismatch']

    def add_evidence(self, image_path, frame_data=None, system_info=None):
        """Add evidence to the incident"""
        self.evidence_image_path = image_path
        if frame_data:
            self.frame_data = frame_data
        if system_info:
            self.system_info = system_info
        self.updated_at = datetime.utcnow()

    def set_confidence_score(self, score):
        """Set the confidence score for the incident"""
        self.confidence_score = max(0.0, min(1.0, float(score)))
        self.updated_at = datetime.utcnow()

    def to_dict(self, include_evidence=False):
        """Convert incident to dictionary representation"""
        data = {
            'id': self.id,
            'session_id': self.session_id,
            'user_id': self.user_id,
            'type': self.type,
            'severity': self.severity,
            'confidence_score': float(self.confidence_score) if self.confidence_score else None,
            'timestamp': self.timestamp.isoformat(),
            'description': self.description,
            'is_resolved': self.is_resolved,
            'auto_resolved': self.auto_resolved,
            'false_positive': self.false_positive,
            'resolved_by': self.resolved_by,
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None,
            'resolution_notes': self.resolution_notes,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'time_since_creation': self.get_time_since_creation(),
            'is_critical': self.is_critical(),
            'requires_immediate_action': self.requires_immediate_action()
        }

        if include_evidence:
            data.update({
                'evidence_image_path': self.evidence_image_path,
                'frame_data': self.frame_data,
                'system_info': self.system_info
            })

        return data

    @staticmethod
    def find_by_session(session_id, include_resolved=False):
        """Find incidents for a specific exam session"""
        query = Incident.query.filter_by(session_id=session_id)
        if not include_resolved:
            query = query.filter_by(is_resolved=False)
        return query.order_by(Incident.timestamp.desc()).all()

    @staticmethod
    def find_by_user(user_id, limit=None):
        """Find incidents for a specific user"""
        query = Incident.query.filter_by(user_id=user_id).order_by(Incident.timestamp.desc())
        if limit:
            query = query.limit(limit)
        return query.all()

    @staticmethod
    def find_unresolved():
        """Find all unresolved incidents"""
        return Incident.query.filter_by(is_resolved=False).order_by(Incident.timestamp.desc()).all()

    @staticmethod
    def find_critical():
        """Find all critical incidents"""
        return Incident.query.filter_by(severity='critical', is_resolved=False).order_by(Incident.timestamp.desc()).all()

    @staticmethod
    def get_incident_statistics(start_date=None, end_date=None):
        """Get incident statistics for a date range"""
        query = Incident.query

        if start_date:
            query = query.filter(Incident.timestamp >= start_date)
        if end_date:
            query = query.filter(Incident.timestamp <= end_date)

        total = query.count()
        resolved = query.filter_by(is_resolved=True).count()
        critical = query.filter_by(severity='critical').count()

        # Count by type
        type_counts = {}
        for incident in query.all():
            if incident.type not in type_counts:
                type_counts[incident.type] = 0
            type_counts[incident.type] += 1

        return {
            'total_incidents': total,
            'resolved_incidents': resolved,
            'unresolved_incidents': total - resolved,
            'critical_incidents': critical,
            'resolution_rate': (resolved / total * 100) if total > 0 else 0,
            'incidents_by_type': type_counts
        }

    def __repr__(self):
        return f'<Incident {self.id} - {self.type} ({self.severity})>'