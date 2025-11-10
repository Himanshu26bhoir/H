"""Exam management routes"""

from flask import Blueprint, request, jsonify
from datetime import datetime, timedelta

from backend.app import db
from backend.models.user import User
from backend.models.exam import ExamSession
from backend.models.incident import Incident
from backend.utils.security import require_jwt, require_admin
from backend.utils.validators import InputValidator, ValidationError
from backend.services.face_recognition import FaceRecognitionService

exams_bp = Blueprint('exams', __name__)

@exams_bp.route('/start', methods=['POST'])
@require_jwt
def start_exam():
    """Start a new exam session"""
    try:
        data = request.get_json()
        validated_data = InputValidator.validate_exam_session_data(data)

        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Check if user already has an active session
        active_session = user.get_active_exam_session()
        if active_session:
            return jsonify({
                'error': 'User already has an active exam session',
                'active_session': active_session.to_dict()
            }), 409

        # Validate face data exists
        if not user.face_encodings:
            return jsonify({'error': 'No face data available for monitoring'}), 400

        # Create new exam session
        exam_session = ExamSession(
            user_id=user.id,
            exam_id=validated_data['exam_id'],
            exam_title=validated_data['exam_title'],
            duration_minutes=validated_data['duration_minutes'],
            status='active',
            webcam_enabled=True,
            monitoring_active=True
        )

        db.session.add(exam_session)
        db.session.commit()

        # Generate WebSocket URL for real-time monitoring
        websocket_url = f"ws://localhost:5000/ws/monitoring?token={request.headers.get('Authorization').split(' ')[1]}"

        response_data = {
            'session_id': exam_session.id,
            'exam_id': exam_session.exam_id,
            'exam_title': exam_session.exam_title,
            'start_time': exam_session.start_time.isoformat(),
            'end_time': exam_session.end_time.isoformat() if exam_session.end_time else None,
            'duration_minutes': exam_session.duration_minutes,
            'websocket_url': websocket_url,
            'monitoring_active': True
        }

        return jsonify({
            'message': 'Exam session started successfully',
            'session': response_data
        }), 201

    except ValidationError as e:
        return jsonify({
            'error': 'Validation failed',
            'details': e.field if isinstance(e.field, dict) else str(e)
        }), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to start exam session'}), 500

@exams_bp.route('/<session_id>/status', methods=['GET'])
@require_jwt
def get_exam_status(session_id):
    """Get current exam session status"""
    try:
        exam_session = ExamSession.query.get(session_id)
        if not exam_session:
            return jsonify({'error': 'Exam session not found'}), 404

        # Check if user owns this session
        if exam_session.user_id != request.current_user_id:
            return jsonify({'error': 'Access denied'}), 403

        # Get detailed session information
        status_data = exam_session.to_dict(include_stats=True)

        # Add incident summary
        incident_count = exam_session.get_incident_count()
        critical_incidents = exam_session.get_incident_count_by_type('critical')
        status_data['incident_summary'] = {
            'total_incidents': incident_count,
            'critical_incidents': critical_incidents,
            'requires_attention': critical_incidents > 0 or incident_count >= 5
        }

        # Add remaining time
        status_data['remaining_time_seconds'] = exam_session.get_remaining_time()
        status_data['is_expired'] = exam_session.is_expired()

        return jsonify({'session': status_data}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get exam status'}), 500

@exams_bp.route('/<session_id>/extend', methods=['POST'])
@require_jwt
def extend_exam_time(session_id):
    """Extend exam session duration"""
    try:
        data = request.get_json()
        additional_minutes = data.get('additional_minutes')
        if not additional_minutes or not isinstance(additional_minutes, int) or additional_minutes < 1:
            return jsonify({'error': 'Valid additional_minutes required (positive integer)'}), 400

        if additional_minutes > 60:  # Limit extension to 60 minutes
            return jsonify({'error': 'Maximum extension time is 60 minutes'}), 400

        exam_session = ExamSession.query.get(session_id)
        if not exam_session:
            return jsonify({'error': 'Exam session not found'}), 404

        # Check if user owns this session
        if exam_session.user_id != request.current_user_id:
            return jsonify({'error': 'Access denied'}), 403

        if not exam_session.is_active():
            return jsonify({'error': 'Cannot extend time for inactive session'}), 400

        # Extend time
        exam_session.extend_time(additional_minutes)
        db.session.commit()

        return jsonify({
            'message': f'Exam time extended by {additional_minutes} minutes',
            'new_end_time': exam_session.end_time.isoformat(),
            'remaining_time_seconds': exam_session.get_remaining_time()
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to extend exam time'}), 500

@exams_bp.route('/<session_id>/complete', methods=['POST'])
@require_jwt
def complete_exam(session_id):
    """Complete exam session"""
    try:
        exam_session = ExamSession.query.get(session_id)
        if not exam_session:
            return jsonify({'error': 'Exam session not found'}), 404

        # Check if user owns this session
        if exam_session.user_id != request.current_user_id:
            return jsonify({'error': 'Access denied'}), 403

        if not exam_session.is_active():
            return jsonify({'error': 'Session is already completed or terminated'}), 400

        # Complete the session
        exam_session.complete()
        db.session.commit()

        # Generate completion summary
        completion_summary = {
            'session_id': exam_session.id,
            'exam_title': exam_session.exam_title,
            'start_time': exam_session.start_time.isoformat(),
            'end_time': exam_session.end_time.isoformat(),
            'duration_actual_minutes': exam_session.get_session_duration(),
            'frames_processed': exam_session.frames_processed,
            'average_verification_score': exam_session.verification_score,
            'total_incidents': exam_session.get_incident_count(),
            'severity_distribution': exam_session.get_severity_distribution()
        }

        return jsonify({
            'message': 'Exam completed successfully',
            'summary': completion_summary
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to complete exam'}), 500

@exams_bp.route('/<session_id>/incidents', methods=['GET'])
@require_jwt
def get_session_incidents(session_id):
    """Get incidents for a specific exam session"""
    try:
        exam_session = ExamSession.query.get(session_id)
        if not exam_session:
            return jsonify({'error': 'Exam session not found'}), 404

        # Check if user owns this session
        if exam_session.user_id != request.current_user_id:
            return jsonify({'error': 'Access denied'}), 403

        # Get query parameters
        include_resolved = request.args.get('include_resolved', 'false').lower() == 'true'
        severity_filter = request.args.get('severity')
        page = int(request.args.get('page', 1))
        per_page = min(int(request.args.get('per_page', 20)), 100)

        # Build query
        query = exam_session.incidents

        if not include_resolved:
            query = query.filter_by(is_resolved=False)

        if severity_filter:
            query = query.filter_by(severity=severity_filter)

        # Paginate results
        paginated = query.order_by(Incident.timestamp.desc()).offset(
            (page - 1) * per_page
        ).limit(per_page).all()

        total = query.count()

        incidents_data = []
        for incident in paginated:
            incident_data = incident.to_dict()
            # Add evidence URL if available
            if incident.evidence_image_path:
                incident_data['evidence_url'] = f"/api/incidents/{incident.id}/evidence"
            incidents_data.append(incident_data)

        return jsonify({
            'incidents': incidents_data,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            }
        }), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get incidents'}), 500

@exams_bp.route('/<session_id>/verify-face', methods=['POST'])
@require_jwt
def verify_session_face(session_id):
    """Manual face verification during exam"""
    try:
        data = request.get_json()
        if not data or not data.get('face_image'):
            return jsonify({'error': 'Face image is required'}), 400

        if not InputValidator.validate_base64_image(data['face_image']):
            return jsonify({'error': 'Invalid face image format'}), 400

        exam_session = ExamSession.query.get(session_id)
        if not exam_session:
            return jsonify({'error': 'Exam session not found'}), 404

        # Check if user owns this session
        if exam_session.user_id != request.current_user_id:
            return jsonify({'error': 'Access denied'}), 403

        if not exam_session.is_active():
            return jsonify({'error': 'Session is not active'}), 400

        user = User.query.get(exam_session.user_id)
        if not user or not user.face_encodings:
            return jsonify({'error': 'No face data available for verification'}), 400

        # Process face verification
        import base64
        face_service = FaceRecognitionService()
        image_bytes = base64.b64decode(data['face_image'].split(',')[1])

        verification_result = face_service.verify_face(
            image_bytes,
            [encoding for encoding in user.face_encodings]
        )

        # Update session verification score if successful
        if verification_result['verified']:
            exam_session.update_verification_score(verification_result['confidence'])
            db.session.commit()

        # Log verification attempt
        if not verification_result['verified']:
            # Create incident for failed verification
            incident = Incident(
                session_id=session_id,
                user_id=user.id,
                type='face_mismatch',
                severity='medium' if verification_result['confidence'] > 0.3 else 'high',
                confidence_score=verification_result['confidence'],
                description=f'Manual face verification failed: {verification_result["match_percentage"]:.1f}% match'
            )
            db.session.add(incident)
            db.session.commit()

        return jsonify({
            'verification': verification_result,
            'session_updated': verification_result['verified']
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Face verification failed'}), 500

@exams_bp.route('/active', methods=['GET'])
@require_jwt
def get_active_exams():
    """Get all active exam sessions (admin only)"""
    try:
        # Check if user is admin
        current_user = User.query.get(request.current_user_id)
        if not current_user.is_admin:
            return jsonify({'error': 'Admin access required'}), 403

        active_sessions = ExamSession.find_active_sessions()

        sessions_data = []
        for session in active_sessions:
            user = User.query.get(session.user_id)
            session_data = session.to_dict(include_stats=True)
            session_data['user_name'] = user.name if user else 'Unknown'
            session_data['user_email'] = user.email if user else 'Unknown'
            session_data['incident_count'] = session.get_incident_count()
            sessions_data.append(session_data)

        return jsonify({
            'active_sessions': sessions_data,
            'total_active': len(sessions_data)
        }), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get active exams'}), 500

@exams_bp.route('/statistics', methods=['GET'])
@require_jwt
def get_exam_statistics():
    """Get exam statistics (admin only)"""
    try:
        # Check if user is admin
        current_user = User.query.get(request.current_user_id)
        if not current_user.is_admin:
            return jsonify({'error': 'Admin access required'}), 403

        # Get date range from query parameters
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')

        if start_date:
            start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
        else:
            start_date = datetime.utcnow() - timedelta(days=30)

        if end_date:
            end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
        else:
            end_date = datetime.utcnow()

        # Calculate statistics
        total_sessions = ExamSession.query.filter(
            ExamSession.created_at.between(start_date, end_date)
        ).count()

        completed_sessions = ExamSession.query.filter(
            ExamSession.created_at.between(start_date, end_date),
            ExamSession.status == 'completed'
        ).count()

        terminated_sessions = ExamSession.query.filter(
            ExamSession.created_at.between(start_date, end_date),
            ExamSession.status == 'terminated'
        ).count()

        # Average session duration
        avg_duration = db.session.query(
            db.func.avg(
                db.func.extract('epoch', ExamSession.end_time) -
                db.func.extract('epoch', ExamSession.start_time)
            )
        ).filter(
            ExamSession.created_at.between(start_date, end_date),
            ExamSession.end_time.isnot(None)
        ).scalar() or 0

        # Incident statistics
        total_incidents = Incident.query.filter(
            Incident.timestamp.between(start_date, end_date)
        ).count()

        critical_incidents = Incident.query.filter(
            Incident.timestamp.between(start_date, end_date),
            Incident.severity == 'critical'
        ).count()

        statistics = {
            'period': {
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat()
            },
            'session_stats': {
                'total_sessions': total_sessions,
                'completed_sessions': completed_sessions,
                'terminated_sessions': terminated_sessions,
                'completion_rate': round((completed_sessions / total_sessions * 100), 2) if total_sessions > 0 else 0,
                'average_duration_minutes': round(avg_duration / 60, 2)
            },
            'incident_stats': {
                'total_incidents': total_incidents,
                'critical_incidents': critical_incidents,
                'incidents_per_session': round(total_incidents / total_sessions, 2) if total_sessions > 0 else 0
            }
        }

        return jsonify({'statistics': statistics}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get statistics'}), 500