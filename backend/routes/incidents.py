"""Incident management routes"""

from flask import Blueprint, request, jsonify, send_file
from datetime import datetime, timedelta

from backend.app import db
from backend.models.incident import Incident
from backend.models.user import User
from backend.models.exam import ExamSession
from backend.utils.security import require_jwt, require_admin
from backend.utils.validators import InputValidator, ValidationError
from backend.services.evidence_service import EvidenceService

incidents_bp = Blueprint('incidents', __name__)

@incidents_bp.route('/', methods=['GET'])
@require_jwt
@require_admin
def get_incidents():
    """Get incidents with filtering and pagination"""
    try:
        # Get query parameters
        session_id = request.args.get('session_id')
        user_id = request.args.get('user_id')
        severity = request.args.get('severity')
        incident_type = request.args.get('type')
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        resolved = request.args.get('resolved', 'all')
        page = int(request.args.get('page', 1))
        per_page = min(int(request.args.get('per_page', 50)), 100)

        # Validate filter parameters
        filter_data = InputValidator.validate_incident_filter({
            'session_id': session_id,
            'severity': severity,
            'start_date': start_date,
            'end_date': end_date,
            'limit': per_page,
            'offset': (page - 1) * per_page
        })

        # Build query
        query = Incident.query.join(User).join(ExamSession)

        # Apply filters
        if session_id:
            query = query.filter(Incident.session_id == session_id)

        if user_id:
            query = query.filter(Incident.user_id == user_id)

        if severity:
            query = query.filter(Incident.severity == severity)

        if incident_type:
            query = query.filter(Incident.type == incident_type)

        if start_date:
            start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            query = query.filter(Incident.timestamp >= start_dt)

        if end_date:
            end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            query = query.filter(Incident.timestamp <= end_dt)

        if resolved != 'all':
            is_resolved = resolved == 'true'
            query = query.filter(Incident.is_resolved == is_resolved)

        # Order by timestamp (newest first)
        query = query.order_by(Incident.timestamp.desc())

        # Get total count
        total = query.count()

        # Paginate
        incidents = query.offset((page - 1) * per_page).limit(per_page).all()

        incidents_data = []
        for incident in incidents:
            incident_data = incident.to_dict(include_evidence=False)
            incident_data['user_name'] = incident.user.name
            incident_data['user_email'] = incident.user.email
            incident_data['exam_title'] = incident.session.exam_title
            incident_data['exam_id'] = incident.session.exam_id
            incidents_data.append(incident_data)

        return jsonify({
            'incidents': incidents_data,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            },
            'filters': {
                'session_id': session_id,
                'user_id': user_id,
                'severity': severity,
                'type': incident_type,
                'resolved': resolved,
                'start_date': start_date,
                'end_date': end_date
            }
        }), 200

    except ValidationError as e:
        return jsonify({
            'error': 'Validation failed',
            'details': e.field if isinstance(e.field, dict) else str(e)
        }), 400
    except Exception as e:
        return jsonify({'error': 'Failed to get incidents'}), 500

@incidents_bp.route('/<incident_id>', methods=['GET'])
@require_jwt
def get_incident(incident_id):
    """Get specific incident details"""
    try:
        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404

        # Check access permissions
        current_user = User.query.get(request.current_user_id)
        if not current_user.is_admin and incident.user_id != current_user.id:
            return jsonify({'error': 'Access denied'}), 403

        incident_data = incident.to_dict(include_evidence=True)

        # Add related information
        incident_data['user_name'] = incident.user.name
        incident_data['user_email'] = incident.user.email
        incident_data['exam_title'] = incident.session.exam_title
        incident_data['exam_id'] = incident.session.exam_id

        # Add evidence URL if available
        if incident.evidence_image_path:
            incident_data['evidence_url'] = f"/api/incidents/{incident_id}/evidence"

        return jsonify({'incident': incident_data}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get incident'}), 500

@incidents_bp.route('/<incident_id>/evidence', methods=['GET'])
@require_jwt
def get_incident_evidence(incident_id):
    """Download evidence image for incident"""
    try:
        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404

        # Check access permissions
        current_user = User.query.get(request.current_user_id)
        if not current_user.is_admin and incident.user_id != current_user.id:
            return jsonify({'error': 'Access denied'}), 403

        if not incident.evidence_image_path:
            return jsonify({'error': 'No evidence available for this incident'}), 404

        # Get file from storage
        from backend.services.storage_service import StorageService
        storage_service = StorageService()
        file_path = storage_service.get_file_path(incident.evidence_image_path)

        if not file_path:
            return jsonify({'error': 'Evidence file not found'}), 404

        # Send file
        return send_file(
            file_path,
            mimetype='image/jpeg',
            as_attachment=False,
            download_name=f"evidence_{incident_id}.jpg"
        )

    except Exception as e:
        return jsonify({'error': 'Failed to get evidence'}), 500

@incidents_bp.route('/<incident_id>/resolve', methods=['POST'])
@require_jwt
@require_admin
def resolve_incident(incident_id):
    """Mark incident as resolved"""
    try:
        data = request.get_json() or {}
        resolution_notes = data.get('resolution_notes', '')
        action_taken = data.get('action_taken', '')
        false_positive = data.get('false_positive', False)

        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404

        if incident.is_resolved:
            return jsonify({'error': 'Incident is already resolved'}), 400

        # Resolve incident
        incident.resolve(
            resolved_by=request.current_user_id,
            resolution_notes=resolution_notes,
            false_positive=false_positive
        )

        # Add action taken if provided
        if action_taken:
            incident.resolution_notes = f"{incident.resolution_notes or ''}\nAction taken: {action_taken}".strip()

        db.session.commit()

        # Log resolution
        from backend.utils.security import SecurityUtils
        SecurityUtils.log_security_event(
            'incident_resolved',
            {
                'incident_id': incident_id,
                'resolution_notes': resolution_notes,
                'false_positive': false_positive,
                'action_taken': action_taken
            },
            request.current_user_id
        )

        return jsonify({
            'message': 'Incident resolved successfully',
            'incident': incident.to_dict()
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to resolve incident'}), 500

@incidents_bp.route('/<incident_id>/report', methods=['GET'])
@require_jwt
def get_incident_report(incident_id):
    """Generate detailed incident report"""
    try:
        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404

        # Check access permissions
        current_user = User.query.get(request.current_user_id)
        if not current_user.is_admin and incident.user_id != current_user.id:
            return jsonify({'error': 'Access denied'}), 403

        # Generate evidence report
        evidence_service = EvidenceService()
        evidence_report = evidence_service.create_evidence_report(incident_id)

        # Build comprehensive report
        report = {
            'incident_info': {
                'id': incident.id,
                'type': incident.type,
                'severity': incident.severity,
                'confidence_score': float(incident.confidence_score) if incident.confidence_score else 0.0,
                'timestamp': incident.timestamp.isoformat(),
                'description': incident.description,
                'is_resolved': incident.is_resolved,
                'false_positive': incident.false_positive,
                'resolution_notes': incident.resolution_notes,
                'resolved_at': incident.resolved_at.isoformat() if incident.resolved_at else None
            },
            'session_info': {
                'session_id': incident.session_id,
                'exam_title': incident.session.exam_title,
                'exam_id': incident.session.exam_id,
                'start_time': incident.session.start_time.isoformat(),
                'duration_minutes': incident.session.duration_minutes,
                'frames_processed': incident.session.frames_processed
            },
            'user_info': {
                'user_id': incident.user_id,
                'user_name': incident.user.name,
                'student_id': incident.user.student_id,
                'email': incident.user.email
            },
            'evidence_analysis': evidence_report or {},
            'related_incidents': [],
            'report_generated_at': datetime.utcnow().isoformat(),
            'generated_by': current_user.name
        }

        # Get related incidents in the same session
        related_incidents = Incident.query.filter(
            Incident.session_id == incident.session_id,
            Incident.id != incident.id,
            Incident.timestamp >= incident.timestamp - timedelta(minutes=30),
            Incident.timestamp <= incident.timestamp + timedelta(minutes=30)
        ).order_by(Incident.timestamp.asc()).limit(10).all()

        for related in related_incidents:
            report['related_incidents'].append({
                'id': related.id,
                'type': related.type,
                'severity': related.severity,
                'timestamp': related.timestamp.isoformat(),
                'confidence_score': float(related.confidence_score) if related.confidence_score else 0.0,
                'description': related.description
            })

        return jsonify({'report': report}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to generate incident report'}), 500

@incidents_bp.route('/statistics', methods=['GET'])
@require_jwt
@require_admin
def get_incident_statistics():
    """Get incident statistics and analytics"""
    try:
        # Get date range
        days = int(request.args.get('days', 30))
        start_date = datetime.utcnow() - timedelta(days=days)

        # Get overall statistics
        stats = Incident.get_incident_statistics(start_date)

        # Get incident type distribution
        type_distribution = db.session.query(
            Incident.type,
            db.func.count(Incident.id).label('count')
        ).filter(
            Incident.timestamp >= start_date
        ).group_by(Incident.type).all()

        # Get severity distribution
        severity_distribution = db.session.query(
            Incident.severity,
            db.func.count(Incident.id).label('count')
        ).filter(
            Incident.timestamp >= start_date
        ).group_by(Incident.severity).all()

        # Get daily incident counts
        daily_counts = db.session.query(
            db.func.date(Incident.timestamp).label('date'),
            db.func.count(Incident.id).label('count')
        ).filter(
            Incident.timestamp >= start_date
        ).group_by(db.func.date(Incident.timestamp)).all()

        # Get top users with most incidents
        top_users = db.session.query(
            User.id,
            User.name,
            User.email,
            db.func.count(Incident.id).label('incident_count')
        ).join(Incident).filter(
            Incident.timestamp >= start_date
        ).group_by(User.id, User.name, User.email).order_by(
            db.func.count(Incident.id).desc()
        ).limit(10).all()

        # Format distributions
        type_dist = {row.type: row.count for row in type_distribution}
        severity_dist = {row.severity: row.count for row in severity_distribution}
        daily_counts_data = {
            row.date.isoformat(): row.count for row in daily_counts
        }

        # Format top users
        top_users_data = []
        for user_row in top_users:
            top_users_data.append({
                'user_id': user_row.id,
                'name': user_row.name,
                'email': user_row.email,
                'incident_count': user_row.incident_count
            })

        statistics = {
            'period': {
                'start_date': start_date.isoformat(),
                'end_date': datetime.utcnow().isoformat(),
                'days': days
            },
            'overall_stats': stats,
            'distributions': {
                'by_type': type_dist,
                'by_severity': severity_dist,
                'daily_counts': daily_counts_data
            },
            'top_users': top_users_data
        }

        return jsonify({'statistics': statistics}), 200

    except Exception as e:
        return jsonify({'error': 'Failed to get incident statistics'}), 500

@incidents_bp.route('/bulk-resolve', methods=['POST'])
@require_jwt
@require_admin
def bulk_resolve_incidents():
    """Resolve multiple incidents at once"""
    try:
        data = request.get_json()
        if not data or 'incident_ids' not in data:
            return jsonify({'error': 'incident_ids are required'}), 400

        incident_ids = data['incident_ids']
        if not isinstance(incident_ids, list) or len(incident_ids) == 0:
            return jsonify({'error': 'incident_ids must be a non-empty array'}), 400

        resolution_notes = data.get('resolution_notes', 'Bulk resolution')
        false_positive = data.get('false_positive', False)

        # Find incidents
        incidents = Incident.query.filter(Incident.id.in_(incident_ids)).all()

        if len(incidents) != len(incident_ids):
            return jsonify({'error': 'One or more incidents not found'}), 404

        # Check if any are already resolved
        already_resolved = [i.id for i in incidents if i.is_resolved]
        if already_resolved:
            return jsonify({
                'error': f'Incidents already resolved: {already_resolved}'
            }), 400

        # Resolve all incidents
        resolved_count = 0
        for incident in incidents:
            incident.resolve(
                resolved_by=request.current_user_id,
                resolution_notes=resolution_notes,
                false_positive=false_positive
            )
            resolved_count += 1

        db.session.commit()

        # Log bulk resolution
        from backend.utils.security import SecurityUtils
        SecurityUtils.log_security_event(
            'bulk_incident_resolved',
            {
                'incident_ids': incident_ids,
                'resolved_count': resolved_count,
                'resolution_notes': resolution_notes,
                'false_positive': false_positive
            },
            request.current_user_id
        )

        return jsonify({
            'message': f'Resolved {resolved_count} incidents successfully',
            'resolved_count': resolved_count
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to resolve incidents'}), 500

@incidents_bp.route('/export', methods=['GET'])
@require_jwt
@require_admin
def export_incidents():
    """Export incidents data"""
    try:
        # Get query parameters
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        format_type = request.args.get('format', 'json')

        # Validate date range
        if start_date:
            start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
        else:
            start_dt = datetime.utcnow() - timedelta(days=30)

        if end_date:
            end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
        else:
            end_dt = datetime.utcnow()

        # Get incidents
        incidents = Incident.query.filter(
            Incident.timestamp.between(start_dt, end_dt)
        ).order_by(Incident.timestamp.desc()).all()

        # Export data
        export_data = {
            'export_info': {
                'start_date': start_dt.isoformat(),
                'end_date': end_dt.isoformat(),
                'total_incidents': len(incidents),
                'export_format': format_type,
                'exported_at': datetime.utcnow().isoformat(),
                'exported_by': request.current_user_id
            },
            'incidents': []
        }

        for incident in incidents:
            incident_data = incident.to_dict(include_evidence=False)
            incident_data['user_name'] = incident.user.name
            incident_data['user_email'] = incident.user.email
            incident_data['exam_title'] = incident.session.exam_title
            export_data['incidents'].append(incident_data)

        # Log export
        from backend.utils.security import SecurityUtils
        SecurityUtils.log_security_event(
            'incidents_exported',
            {
                'count': len(incidents),
                'start_date': start_dt.isoformat(),
                'end_date': end_dt.isoformat(),
                'format': format_type
            },
            request.current_user_id
        )

        if format_type.lower() == 'csv':
            # Convert to CSV format
            import csv
            import io

            output = io.StringIO()
            if export_data['incidents']:
                fieldnames = export_data['incidents'][0].keys()
                writer = csv.DictWriter(output, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(export_data['incidents'])

            response_data = output.getvalue()
            return response_data, 200, {
                'Content-Type': 'text/csv',
                'Content-Disposition': f'attachment; filename=incidents_export_{datetime.utcnow().strftime("%Y%m%d_%H%M%S")}.csv'
            }
        else:
            return jsonify(export_data), 200

    except Exception as e:
        return jsonify({'error': 'Failed to export incidents'}), 500