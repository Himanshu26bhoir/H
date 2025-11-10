"""WebSocket service for real-time monitoring and communication"""

import json
import base64
import logging
import numpy as np
from datetime import datetime
from typing import Dict, Any, Optional, List

from flask import request
from flask_socketio import SocketIO, emit, join_room, leave_room, disconnect

from backend.app import db
from backend.models.user import User
from backend.models.exam import ExamSession
from backend.models.incident import Incident
from backend.services.face_recognition import FaceRecognitionService
from backend.services.alert_system import AlertService
from backend.services.storage_service import StorageService
from backend.utils.security import SecurityUtils

logger = logging.getLogger(__name__)

class WebSocketService:
    """WebSocket service for real-time exam monitoring"""

    def __init__(self, socketio: SocketIO):
        """Initialize WebSocket service"""
        self.socketio = socketio
        self.face_service = FaceRecognitionService()
        self.alert_service = AlertService()
        self.storage_service = StorageService()
        self.active_sessions: Dict[str, Dict] = {}  # session_id -> session_data
        self.admin_connections: Dict[str, str] = {}  # socket_id -> user_id

    def register_handlers(self):
        """Register all WebSocket event handlers"""

        @self.socketio.on('connect')
        def handle_connect():
            """Handle client connection"""
            logger.info(f"Client connected: {request.sid}")
            emit('connection_status', {
                'status': 'connected',
                'message': 'Connected to E-Proctoring system',
                'timestamp': datetime.utcnow().isoformat()
            })

        @self.socketio.on('disconnect')
        def handle_disconnect():
            """Handle client disconnection"""
            logger.info(f"Client disconnected: {request.sid}")

            # Clean up admin connections
            if request.sid in self.admin_connections:
                del self.admin_connections[request.sid]

            # Handle exam session disconnection
            for session_id, session_data in list(self.active_sessions.items()):
                if session_data.get('socket_id') == request.sid:
                    self._handle_session_disconnect(session_id)

        @self.socketio.on('join_monitoring')
        def handle_join_monitoring(data):
            """Handle student joining monitoring session"""
            try:
                token = data.get('token')
                session_id = data.get('session_id')

                if not token or not session_id:
                    emit('error', {'message': 'Token and session_id required'})
                    return

                # Verify JWT token
                payload = SecurityUtils.verify_jwt_token(token)
                if not payload:
                    emit('error', {'message': 'Invalid or expired token'})
                    disconnect()
                    return

                # Verify user and session
                user = User.query.get(payload.get('user_id'))
                if not user:
                    emit('error', {'message': 'User not found'})
                    return

                session = ExamSession.query.get(session_id)
                if not session or session.user_id != user.id:
                    emit('error', {'message': 'Invalid exam session'})
                    return

                if not session.is_active():
                    emit('error', {'message': 'Exam session is not active'})
                    return

                # Join session room
                join_room(f"session_{session_id}")
                join_room(f"user_{user.id}")

                # Store session data
                self.active_sessions[session_id] = {
                    'socket_id': request.sid,
                    'user_id': user.id,
                    'session_id': session_id,
                    'joined_at': datetime.utcnow(),
                    'last_frame': None,
                    'frame_count': 0,
                    'incidents': []
                }

                emit('monitoring_started', {
                    'session_id': session_id,
                    'message': 'Monitoring session started',
                    'timestamp': datetime.utcnow().isoformat()
                })

                # Notify admins
                self._notify_admins('session_started', {
                    'session_id': session_id,
                    'student_name': user.name,
                    'exam_title': session.exam_title
                })

                logger.info(f"User {user.email} joined monitoring for session {session_id}")

            except Exception as e:
                logger.error(f"Error in join_monitoring: {e}")
                emit('error', {'message': 'Failed to start monitoring'})

        @self.socketio.on('leave_monitoring')
        def handle_leave_monitoring(data):
            """Handle student leaving monitoring session"""
            try:
                session_id = data.get('session_id')
                if session_id in self.active_sessions:
                    self._handle_session_disconnect(session_id)

                emit('monitoring_stopped', {
                    'message': 'Monitoring session stopped',
                    'timestamp': datetime.utcnow().isoformat()
                })

            except Exception as e:
                logger.error(f"Error in leave_monitoring: {e}")

        @self.socketio.on('video_frame')
        def handle_video_frame(data):
            """Handle incoming video frame for processing"""
            try:
                session_id = data.get('session_id')
                frame_data = data.get('frame_data')
                timestamp = data.get('timestamp', datetime.utcnow().isoformat())

                if not session_id or not frame_data:
                    emit('error', {'message': 'session_id and frame_data required'})
                    return

                # Check if session is active
                if session_id not in self.active_sessions:
                    emit('error', {'message': 'Session not found or inactive'})
                    return

                session_data = self.active_sessions[session_id]
                session_data['last_frame'] = timestamp
                session_data['frame_count'] += 1

                # Get exam session and user data
                exam_session = ExamSession.query.get(session_id)
                if not exam_session or not exam_session.monitoring_active:
                    return

                user = User.query.get(exam_session.user_id)
                if not user or not user.face_encodings:
                    return

                # Decode base64 image
                try:
                    # Remove data URL prefix if present
                    if 'base64,' in frame_data:
                        frame_data = frame_data.split('base64,')[1]

                    image_bytes = base64.b64decode(frame_data)

                    # Analyze frame
                    analysis = self.face_service.analyze_frame(
                        image_bytes,
                        [np.array(encoding) for encoding in user.face_encodings]
                    )

                    # Update session stats
                    exam_session.increment_frame_count()
                    if analysis['face_analysis'].get('verified'):
                        exam_session.update_verification_score(
                            analysis['face_analysis']['confidence']
                        )
                        exam_session.face_verified_at = datetime.utcnow()

                    db.session.commit()

                    # Process incidents
                    for incident_data in analysis.get('incidents', []):
                        self._handle_incident(
                            session_id,
                            user.id,
                            incident_data,
                            image_bytes,
                            analysis
                        )

                    # Send verification result back to student
                    emit('verification_result', {
                        'verified': analysis['face_analysis'].get('verified', False),
                        'confidence': analysis['face_analysis'].get('confidence', 0.0),
                        'match_percentage': analysis['face_analysis'].get('match_percentage', 0.0),
                        'faces_detected': analysis['face_analysis'].get('faces_detected', 0),
                        'timestamp': timestamp
                    })

                    # Send session status to student
                    if len(analysis['incidents']) > 0:
                        emit('session_status', {
                            'status': 'warning',
                            'message': f"{len(analysis['incidents'])} incidents detected",
                            'incidents_count': len(session_data['incidents']),
                            'timestamp': timestamp
                        })

                except Exception as e:
                    logger.error(f"Error processing frame: {e}")
                    emit('error', {'message': 'Frame processing failed'})

            except Exception as e:
                logger.error(f"Error in video_frame handler: {e}")

        @self.socketio.on('heartbeat')
        def handle_heartbeat(data):
            """Handle heartbeat to keep connection alive"""
            try:
                session_id = data.get('session_id')
                timestamp = data.get('timestamp', datetime.utcnow().isoformat())

                if session_id and session_id in self.active_sessions:
                    session_data = self.active_sessions[session_id]
                    session_data['last_frame'] = timestamp

                    emit('heartbeat_ack', {
                        'timestamp': datetime.utcnow().isoformat()
                    })

            except Exception as e:
                logger.error(f"Error in heartbeat: {e}")

        @self.socketio.on('join_admin')
        def handle_join_admin(data):
            """Handle admin joining dashboard"""
            try:
                token = data.get('token')
                if not token:
                    emit('error', {'message': 'Token required'})
                    return

                # Verify admin token
                payload = SecurityUtils.verify_jwt_token(token)
                if not payload or not payload.get('is_admin'):
                    emit('error', {'message': 'Admin access required'})
                    disconnect()
                    return

                user = User.query.get(payload.get('user_id'))
                if not user or not user.is_admin:
                    emit('error', {'message': 'Invalid admin user'})
                    return

                # Join admin room
                join_room('admin_dashboard')
                self.admin_connections[request.sid] = user.id

                # Send current system stats
                stats = self._get_system_stats()
                emit('system_stats', stats)

                emit('admin_connected', {
                    'message': 'Connected to admin dashboard',
                    'timestamp': datetime.utcnow().isoformat()
                })

                logger.info(f"Admin {user.email} connected to dashboard")

            except Exception as e:
                logger.error(f"Error in join_admin: {e}")
                emit('error', {'message': 'Failed to connect to admin dashboard'})

        @self.socketio.on('session_action')
        def handle_session_action(data):
            """Handle admin session actions"""
            try:
                session_id = data.get('session_id')
                action = data.get('action')  # terminate, warn, investigate
                reason = data.get('reason', 'Action performed by admin')
                admin_id = self.admin_connections.get(request.sid)

                if not session_id or not action or not admin_id:
                    emit('error', {'message': 'session_id, action, and admin access required'})
                    return

                # Verify admin
                admin = User.query.get(admin_id)
                if not admin or not admin.is_admin:
                    emit('error', {'message': 'Admin access required'})
                    return

                # Get exam session
                session = ExamSession.query.get(session_id)
                if not session:
                    emit('error', {'message': 'Session not found'})
                    return

                user = User.query.get(session.user_id)

                # Perform action
                if action == 'terminate':
                    session.terminate(reason)
                    # Notify student
                    self.socketio.emit(
                        'session_terminated',
                        {
                            'reason': reason,
                            'timestamp': datetime.utcnow().isoformat()
                        },
                        room=f"session_{session_id}"
                    )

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
                    db.session.commit()

                    # Notify student
                    self.socketio.emit(
                        'admin_warning',
                        {
                            'message': reason,
                            'timestamp': datetime.utcnow().isoformat()
                        },
                        room=f"session_{session_id}"
                    )

                elif action == 'investigate':
                    # Log investigation action
                    incident = Incident(
                        session_id=session_id,
                        user_id=session.user_id,
                        type='system_error',
                        severity='low',
                        description=f'Admin investigation: {reason}',
                        confidence_score=0.0
                    )
                    db.session.add(incident)
                    db.session.commit()

                # Update all admins
                self._notify_admins('session_action_performed', {
                    'session_id': session_id,
                    'action': action,
                    'admin_name': admin.name,
                    'student_name': user.name if user else 'Unknown',
                    'timestamp': datetime.utcnow().isoformat()
                })

                emit('action_success', {
                    'action': action,
                    'session_id': session_id,
                    'timestamp': datetime.utcnow().isoformat()
                })

            except Exception as e:
                logger.error(f"Error in session_action: {e}")
                emit('error', {'message': 'Failed to perform session action'})

    def _handle_session_disconnect(self, session_id: str):
        """Handle student disconnection from monitoring"""
        try:
            if session_id in self.active_sessions:
                session_data = self.active_sessions[session_id]
                user_id = session_data['user_id']

                # Leave rooms
                leave_room(f"session_{session_id}")
                leave_room(f"user_{user_id}")

                # Update exam session
                exam_session = ExamSession.query.get(session_id)
                if exam_session and exam_session.is_active():
                    exam_session.monitoring_active = False
                    exam_session.termination_reason = 'WebSocket connection lost'
                    db.session.commit()

                # Remove from active sessions
                del self.active_sessions[session_id]

                # Notify admins
                self._notify_admins('session_disconnected', {
                    'session_id': session_id,
                    'timestamp': datetime.utcnow().isoformat()
                })

                logger.info(f"Session {session_id} disconnected")

        except Exception as e:
            logger.error(f"Error handling session disconnect: {e}")

    def _handle_incident(self, session_id: str, user_id: str, incident_data: Dict,
                        image_bytes: bytes, analysis: Dict):
        """Handle detected incident"""
        try:
            # Check if this is a duplicate incident (avoid spam)
            session_data = self.active_sessions.get(session_id, {})
            recent_incidents = session_data.get('incidents', [])
            current_time = datetime.utcnow()

            # Filter recent incidents (last 30 seconds)
            recent_incidents = [
                inc for inc in recent_incidents
                if (current_time - inc['timestamp']).total_seconds() < 30
            ]

            # Check for similar recent incidents
            for recent in recent_incidents:
                if (recent['type'] == incident_data['type'] and
                    recent['severity'] == incident_data['severity']):
                    return  # Skip duplicate

            # Create incident record
            incident = Incident(
                session_id=session_id,
                user_id=user_id,
                type=incident_data['type'],
                severity=incident_data['severity'],
                confidence_score=incident_data['confidence'],
                description=incident_data.get('message', ''),
                frame_data=analysis.get('face_analysis', {}),
                system_info={
                    'total_frames_processed': session_data.get('frame_count', 0),
                    'session_duration': (current_time - session_data.get('joined_at', current_time)).total_seconds()
                }
            )

            db.session.add(incident)
            db.session.flush()  # Get incident ID

            # Save evidence image
            evidence_path = self.storage_service.save_evidence_image(
                session_id,
                incident.id,
                image_bytes,
                analysis
            )

            if evidence_path:
                incident.evidence_image_path = evidence_path

            db.session.commit()

            # Add to session data
            incident['timestamp'] = current_time
            session_data['incidents'].append(incident)
            self.active_sessions[session_id] = session_data

            # Send alert to student
            self.socketio.emit(
                'alert',
                {
                    'incident_id': incident.id,
                    'type': incident_data['type'],
                    'severity': incident_data['severity'],
                    'message': incident_data.get('message', 'Suspicious activity detected'),
                    'timestamp': current_time.isoformat()
                },
                room=f"session_{session_id}"
            )

            # Send alert to admins
            self._notify_admins('new_incident', {
                'incident_id': incident.id,
                'session_id': session_id,
                'type': incident_data['type'],
                'severity': incident_data['severity'],
                'confidence': incident_data['confidence'],
                'message': incident_data.get('message', ''),
                'evidence_image': f"/api/incidents/{incident.id}/evidence" if evidence_path else None,
                'timestamp': current_time.isoformat()
            })

            # Process escalation rules
            self.alert_service.process_incident(incident)

            logger.info(f"Incident {incident.id} created for session {session_id}")

        except Exception as e:
            logger.error(f"Error handling incident: {e}")
            db.session.rollback()

    def _notify_admins(self, event: str, data: Dict):
        """Send notification to all connected admins"""
        try:
            self.socketio.emit(event, data, room='admin_dashboard')
        except Exception as e:
            logger.error(f"Error notifying admins: {e}")

    def _get_system_stats(self) -> Dict[str, Any]:
        """Get current system statistics"""
        try:
            active_sessions = ExamSession.query.filter_by(status='active').count()
            unresolved_incidents = Incident.query.filter_by(is_resolved=False).count()
            critical_incidents = Incident.query.filter_by(severity='critical', is_resolved=False).count()

            return {
                'active_exams': active_sessions,
                'connected_students': len(self.active_sessions),
                'connected_admins': len(self.admin_connections),
                'incidents_today': Incident.query.filter(
                    Incident.timestamp >= datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
                ).count(),
                'unresolved_incidents': unresolved_incidents,
                'critical_incidents': critical_incidents,
                'system_load': self._calculate_system_load(),
                'timestamp': datetime.utcnow().isoformat()
            }

        except Exception as e:
            logger.error(f"Error getting system stats: {e}")
            return {}

    def _calculate_system_load(self) -> float:
        """Calculate system load percentage"""
        try:
            total_capacity = 100  # Base capacity
            current_load = 0

            # Add load for active sessions
            current_load += len(self.active_sessions) * 2  # 2% per session

            # Add load for WebSocket connections
            current_load += len(self.active_sessions) * 0.5  # 0.5% per connection
            current_load += len(self.admin_connections) * 0.5

            return min(100.0, round(current_load, 1))

        except Exception as e:
            logger.error(f"Error calculating system load: {e}")
            return 0.0


# Global instance
ws_service = None

def register_socketio_events(socketio: SocketIO):
    """Register WebSocket events with SocketIO instance"""
    global ws_service
    ws_service = WebSocketService(socketio)
    ws_service.register_handlers()
    return ws_service