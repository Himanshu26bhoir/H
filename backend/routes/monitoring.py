"""Real-time monitoring routes"""

import base64
from flask import Blueprint, request, jsonify, send_file
from datetime import datetime

from backend.app import db
from backend.models.user import User
from backend.models.exam import ExamSession
from backend.models.incident import Incident
from backend.services.face_recognition import FaceRecognitionService
from backend.services.evidence_service import EvidenceService
from backend.utils.security import require_jwt
from backend.utils.validators import InputValidator, ValidationError

monitoring_bp = Blueprint('monitoring', __name__)

@monitoring_bp.route('/verify-face', methods=['POST'])
@require_jwt
def verify_face():
    """Verify face for monitoring session"""
    try:
        data = request.get_json()
        validated_data = InputValidator.validate_face_verification_data(data)

        # Get session and user
        exam_session = ExamSession.query.get(validated_data['session_id'])
        if not exam_session:
            return jsonify({'error': 'Exam session not found'}), 404

        # Check if user owns this session
        if exam_session.user_id != request.current_user_id:
            return jsonify({'error': 'Access denied'}), 403

        if not exam_session.is_active():
            return jsonify({'error': 'Exam session is not active'}), 400

        user = User.query.get(exam_session.user_id)
        if not user or not user.face_encodings:
            return jsonify({'error': 'No face data available for verification'}), 400

        # Process face verification
        face_service = FaceRecognitionService()
        import numpy as np
        image_bytes = base64.b64decode(validated_data['face_image'].split(',')[1])

        verification_result = face_service.verify_face(
            image_bytes,
            [np.array(encoding) for encoding in user.face_encodings]
        )

        # Update session verification score if successful
        if verification_result['verified']:
            exam_session.update_verification_score(verification_result['confidence'])
            db.session.commit()

        # Log verification
        from backend.utils.logging import FaceRecognitionLogger
        FaceRecognitionLogger.log_face_verification(
            user.id,
            exam_session.id,
            verification_result['confidence'],
            verification_result['verified'],
            verification_result.get('faces_detected', 0)
        )

        return jsonify({
            'verified': verification_result['verified'],
            'confidence': verification_result['confidence'],
            'match_percentage': verification_result.get('match_percentage', 0.0),
            'faces_detected': verification_result.get('faces_detected', 0),
            'timestamp': verification_result.get('timestamp')
        }), 200

    except ValidationError as e:
        return jsonify({
            'error': 'Validation failed',
            'details': e.field if isinstance(e.field, dict) else str(e)
        }), 400
    except Exception as e:
        return jsonify({'error': 'Face verification failed'}), 500

@monitoring_bp.route('/analyze-frame', methods=['POST'])
@require_jwt
def analyze_frame():
    """Analyze video frame for monitoring"""
    try:
        data = request.get_json()
        if not data or not data.get('session_id') or not data.get('frame_data'):
            return jsonify({'error': 'session_id and frame_data are required'}), 400

        session_id = data['session_id']
        frame_data = data['frame_data']
        frame_metadata = data.get('metadata', {})

        # Validate session
        exam_session = ExamSession.query.get(session_id)
        if not exam_session:
            return jsonify({'error': 'Exam session not found'}), 404

        # Check if user owns this session
        if exam_session.user_id != request.current_user_id:
            return jsonify({'error': 'Access denied'}), 403

        if not exam_session.is_active() or not exam_session.monitoring_active:
            return jsonify({'error': 'Session monitoring is not active'}), 400

        user = User.query.get(exam_session.user_id)
        if not user or not user.face_encodings:
            return jsonify({'error': 'No face data available for analysis'}), 400

        # Process frame analysis
        face_service = FaceRecognitionService()
        evidence_service = EvidenceService()
        import numpy as np

        # Decode image
        image_bytes = base64.b64decode(frame_data.split(',')[1])

        # Analyze frame
        analysis = face_service.analyze_frame(
            image_bytes,
            [np.array(encoding) for encoding in user.face_encodings]
        )

        # Update session statistics
        exam_session.increment_frame_count()
        exam_session.update_activity()

        if analysis['face_analysis'].get('verified'):
            exam_session.update_verification_score(
                analysis['face_analysis']['confidence']
            )
            exam_session.face_verified_at = datetime.utcnow()

        # Process incidents
        created_incidents = []
        for incident_data in analysis.get('incidents', []):
            # Create incident record
            incident = Incident(
                session_id=session_id,
                user_id=user.id,
                type=incident_data['type'],
                severity=incident_data['severity'],
                confidence_score=incident_data['confidence'],
                description=incident_data.get('message', ''),
                frame_data=analysis.get('face_analysis', {}),
                system_info={
                    'total_frames_processed': exam_session.frames_processed,
                    'session_duration': (datetime.utcnow() - exam_session.start_time).total_seconds()
                }
            )

            db.session.add(incident)
            db.session.flush()  # Get incident ID

            # Save evidence
            evidence_path = evidence_service.capture_evidence(
                session_id,
                incident.id,
                image_bytes,
                frame_metadata
            )

            if evidence_path:
                incident.evidence_image_path = evidence_path

            created_incidents.append({
                'id': incident.id,
                'type': incident.type,
                'severity': incident.severity,
                'confidence': incident.confidence_score,
                'message': incident.description,
                'evidence_url': f"/api/incidents/{incident.id}/evidence" if evidence_path else None
            })

        db.session.commit()

        # Log frame processing
        from backend.utils.logging import FaceRecognitionLogger
        FaceRecognitionLogger.log_face_processing(
            user.id,
            session_id,
            'frame_analysis',
            {
                'faces_detected': analysis['face_analysis'].get('faces_detected', 0),
                'verified': analysis['face_analysis'].get('verified', False),
                'confidence': analysis['face_analysis'].get('confidence', 0.0),
                'incidents_detected': len(created_incidents)
            }
        )

        return jsonify({
            'analysis': analysis,
            'session_stats': {
                'frames_processed': exam_session.frames_processed,
                'verification_score': exam_session.verification_score,
                'last_activity': exam_session.last_activity.isoformat()
            },
            'incidents_created': created_incidents
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Frame analysis failed'}), 500

@monitoring_bp.route('/heartbeat', methods=['POST'])
@require_jwt
def heartbeat():
    """Session heartbeat to maintain connection"""
    try:
        data = request.get_json()
        session_id = data.get('session_id')

        if not session_id:
            return jsonify({'error': 'session_id is required'}), 400

        # Validate session
        exam_session = ExamSession.query.get(session_id)
        if not exam_session:
            return jsonify({'error': 'Exam session not found'}), 404

        # Check if user owns this session
        if exam_session.user_id != request.current_user_id:
            return jsonify({'error': 'Access denied'}), 403

        if not exam_session.is_active():
            return jsonify({'error': 'Session is not active'}), 400

        # Update last activity
        exam_session.update_activity()
        db.session.commit()

        return jsonify({
            'status': 'active',
            'timestamp': datetime.utcnow().isoformat(),
            'session_stats': {
                'frames_processed': exam_session.frames_processed,
                'last_activity': exam_session.last_activity.isoformat(),
                'remaining_time': exam_session.get_remaining_time()
            }
        }), 200

    except Exception as e:
        return jsonify({'error': 'Heartbeat failed'}), 500

@monitoring_bp.route('/system-status', methods=['GET'])
@require_jwt
def get_system_status():
    """Get system monitoring status"""
    try:
        # Check if user is admin for detailed system status
        current_user = User.query.get(request.current_user_id)
        is_admin = current_user.is_admin if current_user else False

        status = {
            'timestamp': datetime.utcnow().isoformat(),
            'service_status': {
                'face_recognition': 'active',
                'websocket_service': 'active',
                'database': 'active',
                'storage_service': 'active'
            },
            'performance_metrics': {}
        }

        if is_admin:
            # Add detailed metrics for admins
            from backend.utils.monitoring import get_system_metrics, performance_monitor

            # System metrics
            system_metrics = get_system_metrics()
            status['system_metrics'] = system_metrics

            # Performance metrics
            perf_metrics = performance_monitor.get_all_metrics()
            status['performance_metrics'] = perf_metrics

            # Active sessions count
            active_sessions = ExamSession.find_active_sessions()
            status['active_sessions'] = len(active_sessions)

            # Recent incidents
            recent_incidents = Incident.query.filter(
                Incident.timestamp >= datetime.utcnow().replace(microsecond=0, second=0, minute=0)
            ).count()
            status['incidents_today'] = recent_incidents

        else:
            # Limited info for regular users
            active_sessions = ExamSession.query.filter_by(
                user_id=current_user.id,
                status='active'
            ).count()
            status['user_active_sessions'] = active_sessions

        return jsonify(status), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get system status'}), 500

@monitoring_bp.route('/test-face-recognition', methods=['POST'])
@require_jwt
def test_face_recognition():
    """Test face recognition with sample image"""
    try:
        data = request.get_json()
        if not data or not data.get('face_image'):
            return jsonify({'error': 'face_image is required'}), 400

        if not InputValidator.validate_base64_image(data['face_image']):
            return jsonify({'error': 'Invalid face image format'}), 400

        user = User.query.get(request.current_user_id)
        if not user or not user.face_encodings:
            return jsonify({'error': 'No face data available for testing'}), 400

        # Test face recognition
        face_service = FaceRecognitionService()
        image_bytes = base64.b64decode(data['face_image'].split(',')[1])

        test_result = face_service.verify_face(
            image_bytes,
            [encoding for encoding in user.face_encodings]
        )

        # Add test-specific information
        test_result['test_timestamp'] = datetime.utcnow().isoformat()
        test_result['user_encodings_count'] = len(user.face_encodings)

        return jsonify({
            'test_result': test_result,
            'service_info': face_service.get_face_recognition_stats()
        }), 200

    except Exception as e:
        return jsonify({'error': 'Face recognition test failed'}), 500

@monitoring_bp.route('/calibration', methods=['GET'])
@require_jwt
def get_calibration_info():
    """Get face recognition calibration information"""
    try:
        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        face_service = FaceRecognitionService()

        calibration_info = {
            'user_info': {
                'has_face_data': bool(user.face_encodings),
                'face_encodings_count': len(user.face_encodings) if user.face_encodings else 0,
                'last_enrollment': user.updated_at.isoformat() if user.face_encodings else None
            },
            'system_settings': face_service.get_face_recognition_stats(),
            'recommendations': []
        }

        # Add recommendations based on user data
        if not user.face_encodings:
            calibration_info['recommendations'].append(
                'Please complete face enrollment to enable monitoring'
            )
        elif len(user.face_encodings) < 3:
            calibration_info['recommendations'].append(
                'Consider adding more face images for better recognition accuracy'
            )

        # Check recent performance
        recent_sessions = user.exam_sessions.filter(
            ExamSession.start_time >= datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        ).all()

        if recent_sessions:
            avg_score = sum(s.verification_score or 0 for s in recent_sessions) / len(recent_sessions)
            if avg_score < 0.7:
                calibration_info['recommendations'].append(
                    'Recent verification scores are low. Consider re-enrolling with better lighting'
                )

        return jsonify(calibration_info), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get calibration info'}), 500