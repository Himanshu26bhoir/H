"""Admin dashboard and management routes"""

from flask import Blueprint, request, jsonify
from datetime import datetime, timedelta

from backend.app import db
from backend.models.user import User
from backend.models.exam import ExamSession
from backend.models.incident import Incident
from backend.utils.security import require_jwt, require_admin
from backend.utils.validators import InputValidator, ValidationError
from backend.utils.monitoring import health_checker, alert_manager
from backend.services.storage_service import StorageService
from backend.services.alert_system import AlertService

admin_bp = Blueprint('admin', __name__)

@admin_bp.route('/dashboard/stats', methods=['GET'])
@require_jwt
@require_admin
def get_dashboard_stats():
    """Get admin dashboard statistics"""
    try:
        # Time ranges
        now = datetime.utcnow()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = now - timedelta(days=7)
        month_start = now - timedelta(days=30)

        # User statistics
        total_users = User.query.count()
        active_users = User.query.filter_by(is_active=True).count()
        admin_users = User.query.filter_by(is_admin=True).count()
        new_users_today = User.query.filter(User.created_at >= today_start).count()
        new_users_week = User.query.filter(User.created_at >= week_start).count()

        # Exam session statistics
        total_sessions = ExamSession.query.count()
        active_sessions = ExamSession.query.filter_by(status='active').count()
        completed_sessions = ExamSession.query.filter_by(status='completed').count()
        terminated_sessions = ExamSession.query.filter_by(status='terminated').count()

        sessions_today = ExamSession.query.filter(ExamSession.created_at >= today_start).count()
        sessions_week = ExamSession.query.filter(ExamSession.created_at >= week_start).count()

        # Incident statistics
        total_incidents = Incident.query.count()
        unresolved_incidents = Incident.query.filter_by(is_resolved=False).count()
        critical_incidents = Incident.query.filter_by(severity='critical', is_resolved=False).count()

        incidents_today = Incident.query.filter(Incident.timestamp >= today_start).count()
        incidents_week = Incident.query.filter(Incident.timestamp >= week_start).count()

        # System health
        health_status = health_checker.run_all_checks()

        # Active alerts
        active_alerts = alert_manager.get_active_alerts()

        stats = {
            'timestamp': now.isoformat(),
            'user_stats': {
                'total_users': total_users,
                'active_users': active_users,
                'admin_users': admin_users,
                'new_users_today': new_users_today,
                'new_users_week': new_users_week
            },
            'exam_stats': {
                'total_sessions': total_sessions,
                'active_sessions': active_sessions,
                'completed_sessions': completed_sessions,
                'terminated_sessions': terminated_sessions,
                'sessions_today': sessions_today,
                'sessions_week': sessions_week,
                'completion_rate': round((completed_sessions / total_sessions * 100), 2) if total_sessions > 0 else 0
            },
            'incident_stats': {
                'total_incidents': total_incidents,
                'unresolved_incidents': unresolved_incidents,
                'critical_incidents': critical_incidents,
                'incidents_today': incidents_today,
                'incidents_week': incidents_week,
                'incidents_per_session': round(total_incidents / total_sessions, 2) if total_sessions > 0 else 0
            },
            'system_health': {
                'overall_status': health_status['overall_status'],
                'critical_failures': health_status['critical_failures'],
                'total_checks': health_status['total_checks']
            },
            'active_alerts': {
                'count': len(active_alerts),
                'alerts': active_alerts[:5]  # Latest 5 alerts
            }
        }

        return jsonify({'stats': stats}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get dashboard stats'}), 500

@admin_bp.route('/exams', methods=['GET'])
@require_jwt
@require_admin
def get_all_exams():
    """Get all exam sessions with filtering and pagination"""
    try:
        # Get query parameters
        status_filter = request.args.get('status', 'all')
        page = int(request.args.get('page', 1))
        per_page = min(int(request.args.get('per_page', 50)), 100)
        search = request.args.get('search', '').strip()

        # Build query
        query = ExamSession.query.join(User)

        # Apply status filter
        if status_filter != 'all':
            query = query.filter(ExamSession.status == status_filter)

        # Apply search filter
        if search:
            search_pattern = f"%{search}%"
            query = query.filter(
                db.or_(
                    User.name.ilike(search_pattern),
                    User.email.ilike(search_pattern),
                    User.student_id.ilike(search_pattern),
                    ExamSession.exam_title.ilike(search_pattern),
                    ExamSession.exam_id.ilike(search_pattern)
                )
            )

        # Order by creation time
        query = query.order_by(ExamSession.created_at.desc())

        # Paginate
        total = query.count()
        exams = query.offset((page - 1) * per_page).limit(per_page).all()

        exams_data = []
        for exam in exams:
            exam_data = exam.to_dict(include_stats=True)
            exam_data['user_name'] = exam.user.name
            exam_data['user_email'] = exam.user.email
            exam_data['incident_count'] = exam.get_incident_count()
            exam_data['severity_distribution'] = exam.get_severity_distribution()
            exams_data.append(exam_data)

        return jsonify({
            'exams': exams_data,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            },
            'filters': {
                'status': status_filter,
                'search': search
            }
        }), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get exams'}), 500

@admin_bp.route('/users', methods=['GET'])
@require_jwt
@require_admin
def get_all_users():
    """Get all users with filtering and pagination"""
    try:
        # Get query parameters
        status_filter = request.args.get('status', 'all')
        role_filter = request.args.get('role', 'all')
        page = int(request.args.get('page', 1))
        per_page = min(int(request.args.get('per_page', 50)), 100)
        search = request.args.get('search', '').strip()

        # Build query
        query = User.query

        # Apply status filter
        if status_filter == 'active':
            query = query.filter_by(is_active=True)
        elif status_filter == 'inactive':
            query = query.filter_by(is_active=False)

        # Apply role filter
        if role_filter == 'admin':
            query = query.filter_by(is_admin=True)
        elif role_filter == 'student':
            query = query.filter_by(is_admin=False)

        # Apply search filter
        if search:
            search_pattern = f"%{search}%"
            query = query.filter(
                db.or_(
                    User.name.ilike(search_pattern),
                    User.email.ilike(search_pattern),
                    User.student_id.ilike(search_pattern)
                )
            )

        # Order by creation time
        query = query.order_by(User.created_at.desc())

        # Paginate
        total = query.count()
        users = query.offset((page - 1) * per_page).limit(per_page).all()

        users_data = []
        for user in users:
            user_data = user.to_dict()
            user_data['exam_statistics'] = {
                'total_sessions': user.exam_sessions.count(),
                'completed_sessions': user.exam_sessions.filter_by(status='completed').count(),
                'total_incidents': user.incidents.count()
            }
            users_data.append(user_data)

        return jsonify({
            'users': users_data,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            },
            'filters': {
                'status': status_filter,
                'role': role_filter,
                'search': search
            }
        }), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get users'}), 500

@admin_bp.route('/users/<user_id>/toggle-status', methods=['POST'])
@require_jwt
@require_admin
def toggle_user_status(user_id):
    """Toggle user active/inactive status"""
    try:
        user = User.query.get(user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Don't allow deactivating own account
        if user.id == request.current_user_id:
            return jsonify({'error': 'Cannot deactivate your own account'}), 400

        # Toggle status
        user.is_active = not user.is_active
        db.session.commit()

        status_text = 'activated' if user.is_active else 'deactivated'

        return jsonify({
            'message': f'User {status_text} successfully',
            'user': user.to_dict()
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to toggle user status'}), 500

@admin_bp.route('/system/health', methods=['GET'])
@require_jwt
@require_admin
def get_system_health():
    """Get detailed system health information"""
    try:
        # Run all health checks
        health_status = health_checker.run_all_checks()

        # Get system metrics
        from backend.utils.monitoring import get_system_metrics
        system_metrics = get_system_metrics()

        # Get performance metrics
        from backend.utils.monitoring import performance_monitor
        perf_metrics = performance_monitor.get_all_metrics()

        # Get storage stats
        storage_service = StorageService()
        storage_stats = storage_service.get_storage_stats()

        health_info = {
            'timestamp': datetime.utcnow().isoformat(),
            'health_checks': health_status,
            'system_metrics': system_metrics,
            'performance_metrics': perf_metrics,
            'storage_stats': storage_stats,
            'active_alerts': alert_manager.get_active_alerts()
        }

        return jsonify(health_info), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get system health'}), 500

@admin_bp.route('/system/alerts', methods=['GET'])
@require_jwt
@require_admin
def get_system_alerts():
    """Get system alerts"""
    try:
        hours = int(request.args.get('hours', 24))
        active_only = request.args.get('active_only', 'false').lower() == 'true'

        if active_only:
            alerts = alert_manager.get_active_alerts()
        else:
            alerts = alert_manager.get_alert_history(hours)

        return jsonify({
            'alerts': alerts,
            'count': len(alerts),
            'hours': hours,
            'active_only': active_only
        }), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get alerts'}), 500

@admin_bp.route('/system/alerts/<alert_name>/resolve', methods=['POST'])
@require_jwt
@require_admin
def resolve_alert(alert_name):
    """Resolve a system alert"""
    try:
        alert_manager.resolve_alert(alert_name)

        return jsonify({
            'message': f'Alert {alert_name} resolved successfully'
        }), 200

    except Exception as e:
        return jsonify({'error': 'Failed to resolve alert'}), 500

@admin_bp.route('/session/<session_id>/action', methods=['POST'])
@require_jwt
@require_admin
def perform_session_action(session_id):
    """Perform action on exam session"""
    try:
        data = request.get_json()
        action = data.get('action')
        reason = data.get('reason', 'Action performed by admin')

        if not action:
            return jsonify({'error': 'Action is required'}), 400

        valid_actions = ['terminate', 'warn', 'investigate']
        if action not in valid_actions:
            return jsonify({'error': f'Invalid action. Must be one of: {valid_actions}'}), 400

        # Get session
        session = ExamSession.query.get(session_id)
        if not session:
            return jsonify({'error': 'Exam session not found'}), 404

        user = User.query.get(session.user_id)

        # Perform action
        if action == 'terminate':
            session.terminate(reason)
            action_description = f"Session terminated by admin: {reason}"
        elif action == 'warn':
            # Create warning incident
            incident = Incident(
                session_id=session_id,
                user_id=session.user_id,
                type='suspicious_behavior',
                severity='medium',
                description=f'Admin warning: {reason}',
                confidence_score=1.0
            )
            db.session.add(incident)
            action_description = f"Warning sent to user: {reason}"
        elif action == 'investigate':
            # Log investigation
            incident = Incident(
                session_id=session_id,
                user_id=session.user_id,
                type='system_error',
                severity='low',
                description=f'Admin investigation: {reason}',
                confidence_score=0.0
            )
            db.session.add(incident)
            action_description = f"Investigation initiated: {reason}"

        db.session.commit()

        # Log admin action
        from backend.utils.security import SecurityUtils
        SecurityUtils.log_security_event(
            'admin_session_action',
            {
                'action': action,
                'session_id': session_id,
                'user_id': session.user_id,
                'reason': reason
            },
            request.current_user_id
        )

        return jsonify({
            'message': 'Action performed successfully',
            'action': action,
            'session_id': session_id,
            'user_name': user.name if user else 'Unknown',
            'description': action_description,
            'timestamp': datetime.utcnow().isoformat()
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to perform session action'}), 500

@admin_bp.route('/analytics/performance', methods=['GET'])
@require_jwt
@require_admin
def get_performance_analytics():
    """Get performance analytics data"""
    try:
        # Get date range
        days = int(request.args.get('days', 30))
        start_date = datetime.utcnow() - timedelta(days=days)

        # Session performance metrics
        session_metrics = db.session.query(
            db.func.count(ExamSession.id).label('total_sessions'),
            db.func.count(db.case([(ExamSession.status == 'completed', 1)])).label('completed_sessions'),
            db.func.avg(ExamSession.verification_score).label('avg_verification_score'),
            db.func.sum(ExamSession.frames_processed).label('total_frames')
        ).filter(
            ExamSession.created_at >= start_date
        ).first()

        # Incident metrics
        incident_metrics = db.session.query(
            db.func.count(Incident.id).label('total_incidents'),
            db.func.count(db.case([(Incident.severity == 'critical', 1)])).label('critical_incidents')
        ).filter(
            Incident.timestamp >= start_date
        ).first()

        # User activity metrics
        user_metrics = db.session.query(
            db.func.count(User.id).label('active_users')
        ).filter(
            User.last_login >= start_date,
            User.is_active == True
        ).first()

        # Calculate completion rate
        total_sessions = session_metrics.total_sessions or 0
        completed_sessions = session_metrics.completed_sessions or 0
        completion_rate = (completed_sessions / total_sessions * 100) if total_sessions > 0 else 0

        analytics = {
            'period': {
                'start_date': start_date.isoformat(),
                'end_date': datetime.utcnow().isoformat(),
                'days': days
            },
            'session_performance': {
                'total_sessions': total_sessions,
                'completed_sessions': completed_sessions,
                'completion_rate': round(completion_rate, 2),
                'avg_verification_score': round(float(session_metrics.avg_verification_score or 0), 3),
                'total_frames_processed': session_metrics.total_frames or 0
            },
            'incident_performance': {
                'total_incidents': incident_metrics.total_incidents or 0,
                'critical_incidents': incident_metrics.critical_incidents or 0,
                'incidents_per_session': round((incident_metrics.total_incidents or 0) / total_sessions, 2) if total_sessions > 0 else 0
            },
            'user_activity': {
                'active_users': user_metrics.active_users or 0
            }
        }

        return jsonify({'analytics': analytics}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get performance analytics'}), 500

@admin_bp.route('/settings/alert-rules', methods=['GET'])
@require_jwt
@require_admin
def get_alert_rules():
    """Get current alert rules"""
    try:
        alert_service = AlertService()
        rules = alert_service.rules

        rules_data = {}
        for rule_name, rule in rules.items():
            rules_data[rule_name] = {
                'incident_type': rule.incident_type,
                'severity_threshold': rule.severity_threshold,
                'count_threshold': rule.count_threshold,
                'time_window_minutes': rule.time_window_minutes,
                'auto_action': rule.auto_action
            }

        return jsonify({'rules': rules_data}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get alert rules'}), 500

@admin_bp.route('/settings/alert-rules', methods=['PUT'])
@require_jwt
@require_admin
def update_alert_rules():
    """Update alert rules"""
    try:
        data = request.get_json()
        if not data or 'rules' not in data:
            return jsonify({'error': 'Rules data is required'}), 400

        alert_service = AlertService()
        success = alert_service.update_rules(data['rules'])

        if success:
            return jsonify({'message': 'Alert rules updated successfully'}), 200
        else:
            return jsonify({'error': 'Failed to update alert rules'}), 500

    except Exception as e:
        return jsonify({'error': 'Failed to update alert rules'}), 500