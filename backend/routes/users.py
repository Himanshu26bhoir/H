"""User management routes"""

from flask import Blueprint, request, jsonify
from datetime import datetime

from backend.app import db
from backend.models.user import User
from backend.models.exam import ExamSession
from backend.services.face_recognition import FaceRecognitionService
from backend.services.storage_service import StorageService
from backend.utils.security import require_jwt, SecurityUtils
from backend.utils.validators import InputValidator, ValidationError

users_bp = Blueprint('users', __name__)

@users_bp.route('/profile', methods=['GET'])
@require_jwt
def get_profile():
    """Get current user profile"""
    try:
        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Add additional profile data
        profile_data = user.to_dict()

        # Add exam statistics
        total_sessions = user.exam_sessions.count()
        completed_sessions = user.exam_sessions.filter_by(status='completed').count()
        terminated_sessions = user.exam_sessions.filter_by(status='terminated').count()
        total_incidents = user.incidents.count()

        profile_data.update({
            'exam_statistics': {
                'total_sessions': total_sessions,
                'completed_sessions': completed_sessions,
                'terminated_sessions': terminated_sessions,
                'success_rate': (completed_sessions / total_sessions * 100) if total_sessions > 0 else 0,
                'total_incidents': total_incidents
            }
        })

        return jsonify({'user': profile_data}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get profile'}), 500

@users_bp.route('/profile', methods=['PUT'])
@require_jwt
def update_profile():
    """Update current user profile"""
    try:
        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400

        # Update allowed fields
        if 'name' in data:
            name = data['name'].strip()
            if len(name) < 2 or len(name) > 100:
                return jsonify({'error': 'Name must be between 2 and 100 characters'}), 400
            user.name = name

        if 'email' in data:
            email = data['email'].strip().lower()
            if not SecurityUtils.validate_email(email):
                return jsonify({'error': 'Invalid email format'}), 400

            # Check if email is already taken by another user
            existing_user = User.query.filter_by(email=email).first()
            if existing_user and existing_user.id != user.id:
                return jsonify({'error': 'Email already exists'}), 409

            user.email = email

        # Update face encodings if provided
        if 'face_images' in data:
            face_images = data['face_images']
            if len(face_images) < 3:
                return jsonify({'error': 'At least 3 face images are required'}), 400

            # Process face images
            face_encodings = []
            try:
                import base64
                face_service = FaceRecognitionService()

                for i, image_data in enumerate(face_images):
                    if not InputValidator.validate_base64_image(image_data):
                        return jsonify({'error': f'Invalid face image format at index {i+1}'}), 400

                    image_bytes = base64.b64decode(image_data.split(',')[1])
                    encoding = face_service.extract_face_encoding(image_bytes)
                    if encoding is None:
                        return jsonify({'error': f'No face detected in image {i+1}'}), 400

                    face_encodings.append(encoding)

                # Update user face data
                user.clear_face_encodings()
                for encoding in face_encodings:
                    user.add_face_encoding(encoding)

                # Save new profile image
                if face_images:
                    profile_image_data = base64.b64decode(face_images[0].split(',')[1])
                    storage_service = StorageService()
                    face_image_path = storage_service.save_profile_image(
                        user.student_id,
                        profile_image_data
                    )
                    user.face_image_path = face_image_path

            except Exception as e:
                return jsonify({'error': 'Face processing failed'}), 500

        db.session.commit()
        return jsonify({
            'message': 'Profile updated successfully',
            'user': user.to_dict()
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to update profile'}), 500

@users_bp.route('/exams', methods=['GET'])
@require_jwt
def get_user_exams():
    """Get current user's exam sessions"""
    try:
        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Get query parameters
        status_filter = request.args.get('status')
        page = int(request.args.get('page', 1))
        per_page = min(int(request.args.get('per_page', 20)), 100)

        # Build query
        query = user.exam_sessions

        if status_filter:
            query = query.filter_by(status=status_filter)

        # Paginate results
        paginated = query.order_by(ExamSession.created_at.desc()).offset(
            (page - 1) * per_page
        ).limit(per_page).all()

        total = query.count()

        exams_data = []
        for exam in paginated:
            exam_data = exam.to_dict(include_stats=True)
            exam_data['incident_count'] = exam.get_incident_count()
            exams_data.append(exam_data)

        return jsonify({
            'exams': exams_data,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            }
        }), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get exams'}), 500

@users_bp.route('/statistics', methods=['GET'])
@require_jwt
def get_user_statistics():
    """Get current user's statistics"""
    try:
        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Calculate statistics
        total_sessions = user.exam_sessions.count()
        completed_sessions = user.exam_sessions.filter_by(status='completed').count()
        active_sessions = user.exam_sessions.filter_by(status='active').count()
        terminated_sessions = user.exam_sessions.filter_by(status='terminated').count()

        # Incident statistics
        total_incidents = user.incidents.count()
        unresolved_incidents = user.incidents.filter_by(is_resolved=False).count()
        critical_incidents = user.incidents.filter_by(severity='critical', is_resolved=False).count()

        # Time-based statistics
        from datetime import timedelta
        last_30_days = datetime.utcnow() - timedelta(days=30)
        recent_sessions = user.exam_sessions.filter(
            ExamSession.created_at >= last_30_days
        ).count()

        recent_incidents = user.incidents.filter(
            Incident.timestamp >= last_30_days
        ).count()

        # Success rate
        success_rate = (completed_sessions / total_sessions * 100) if total_sessions > 0 else 0

        # Average verification score for recent sessions
        avg_verification_score = db.session.query(
            db.func.avg(ExamSession.verification_score)
        ).filter(
            ExamSession.user_id == user.id,
            ExamSession.verification_score.isnot(None)
        ).scalar() or 0

        statistics = {
            'session_stats': {
                'total_sessions': total_sessions,
                'completed_sessions': completed_sessions,
                'active_sessions': active_sessions,
                'terminated_sessions': terminated_sessions,
                'success_rate': round(success_rate, 2),
                'recent_sessions_30d': recent_sessions
            },
            'incident_stats': {
                'total_incidents': total_incidents,
                'unresolved_incidents': unresolved_incidents,
                'critical_incidents': critical_incidents,
                'recent_incidents_30d': recent_incidents
            },
            'performance_stats': {
                'average_verification_score': round(float(avg_verification_score), 3),
                'total_frames_processed': db.session.query(
                    db.func.sum(ExamSession.frames_processed)
                ).filter_by(user_id=user.id).scalar() or 0
            },
            'profile_info': {
                'member_since': user.created_at.isoformat(),
                'last_login': user.last_login.isoformat() if user.last_login else None,
                'face_enrollments': len(user.face_encodings) if user.face_encodings else 0
            }
        }

        return jsonify({'statistics': statistics}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get statistics'}), 500

@users_bp.route('/delete-account', methods=['DELETE'])
@require_jwt
def delete_account():
    """Delete user account (with confirmation)"""
    try:
        data = request.get_json()
        if not data or not data.get('confirmation'):
            return jsonify({'error': 'Account deletion requires confirmation'}), 400

        confirmation = data['confirmation'].lower()
        if confirmation != 'delete my account':
            return jsonify({'error': 'Invalid confirmation phrase'}), 400

        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Check for active sessions
        active_sessions = user.exam_sessions.filter_by(status='active').count()
        if active_sessions > 0:
            return jsonify({
                'error': 'Cannot delete account with active exam sessions'
            }), 400

        # Log security event
        SecurityUtils.log_security_event(
            'account_deletion',
            f'User account deleted: {user.email}',
            user.id
        )

        # Delete user (cascade will delete related records)
        db.session.delete(user)
        db.session.commit()

        return jsonify({'message': 'Account deleted successfully'}), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to delete account'}), 500

@users_bp.route('/verify-face', methods=['POST'])
@require_jwt
def verify_face():
    """Manual face verification checkpoint"""
    try:
        data = request.get_json()
        if not data or not data.get('face_image'):
            return jsonify({'error': 'Face image is required'}), 400

        if not InputValidator.validate_base64_image(data['face_image']):
            return jsonify({'error': 'Invalid face image format'}), 400

        user = User.query.get(request.current_user_id)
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

        return jsonify({
            'verification': verification_result
        }), 200

    except Exception as e:
        return jsonify({'error': 'Face verification failed'}), 500

@users_bp.route('/export-data', methods=['GET'])
@require_jwt
def export_user_data():
    """Export user data (GDPR compliance)"""
    try:
        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Gather all user data
        export_data = {
            'user_profile': user.to_dict(include_sensitive=True),
            'exam_sessions': [exam.to_dict() for exam in user.exam_sessions.all()],
            'incidents': [incident.to_dict(include_evidence=False) for incident in user.incidents.all()],
            'export_timestamp': datetime.utcnow().isoformat()
        }

        # Log data export
        SecurityUtils.log_security_event(
            'data_export',
            f'User data exported: {user.email}',
            user.id
        )

        return jsonify(export_data), 200

    except Exception as e:
        return jsonify({'error': 'Failed to export data'}), 500