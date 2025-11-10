"""Alert system for managing incident detection and notifications"""

import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from flask import current_app

from backend.app import db
from backend.models.incident import Incident
from backend.models.exam import ExamSession
from backend.utils.database import DatabaseManager

logger = logging.getLogger(__name__)

@dataclass
class AlertRule:
    """Alert rule configuration"""
    incident_type: str
    severity_threshold: str
    count_threshold: int
    time_window_minutes: int
    auto_action: Optional[str] = None

class AlertService:
    """Service for managing alerts and incident processing"""

    def __init__(self):
        """Initialize alert service"""
        self.rules = self._load_alert_rules()
        self.processed_alerts = {}  # Cache for recent alerts

    def _load_alert_rules(self) -> Dict[str, AlertRule]:
        """Load alert rules from configuration"""
        return {
            'no_face': AlertRule(
                incident_type='no_face',
                severity_threshold='medium',
                count_threshold=3,
                time_window_minutes=5,
                auto_action='warn'
            ),
            'multiple_faces': AlertRule(
                incident_type='multiple_faces',
                severity_threshold='high',
                count_threshold=1,
                time_window_minutes=1,
                auto_action='notify'
            ),
            'face_mismatch': AlertRule(
                incident_type='face_mismatch',
                severity_threshold='medium',
                count_threshold=2,
                time_window_minutes=3,
                auto_action='warn'
            ),
            'face_obscured': AlertRule(
                incident_type='face_obscured',
                severity_threshold='medium',
                count_threshold=3,
                time_window_minutes=5,
                auto_action='warn'
            ),
            'looking_away': AlertRule(
                incident_type='looking_away',
                severity_threshold='low',
                count_threshold=5,
                time_window_minutes=10,
                auto_action=None
            )
        }

    def process_incident(self, incident: Incident) -> Dict[str, Any]:
        """Process a new incident and determine alert actions"""
        try:
            alert_result = {
                'incident_id': incident.id,
                'alerts_generated': [],
                'actions_taken': [],
                'escalation_level': 0
            }

            # Get incident rule
            rule = self.rules.get(incident.type)
            if not rule:
                logger.warning(f"No rule found for incident type: {incident.type}")
                return alert_result

            # Check incident severity against rule threshold
            if self._should_trigger_alert(incident, rule):
                # Generate alert
                alert = self._generate_alert(incident, rule)
                alert_result['alerts_generated'].append(alert)

                # Check for escalation
                escalation_info = self._check_escalation(incident)
                if escalation_info['should_escalate']:
                    alert_result['actions_taken'].append(escalation_info['action'])
                    alert_result['escalation_level'] = escalation_info['level']

                # Apply auto-actions
                auto_action = self._apply_auto_action(incident, rule)
                if auto_action:
                    alert_result['actions_taken'].append(auto_action)

                # Check for session termination conditions
                if self._should_terminate_session(incident):
                    termination_action = self._terminate_session(incident.session_id)
                    if termination_action:
                        alert_result['actions_taken'].append(termination_action)

            # Log alert processing
            logger.info(f"Processed incident {incident.id}: {len(alert_result['alerts_generated'])} alerts, "
                       f"{len(alert_result['actions_taken'])} actions")

            return alert_result

        except Exception as e:
            logger.error(f"Error processing incident {incident.id}: {e}")
            return {
                'incident_id': incident.id,
                'error': str(e),
                'alerts_generated': [],
                'actions_taken': []
            }

    def _should_trigger_alert(self, incident: Incident, rule: AlertRule) -> bool:
        """Determine if alert should be triggered for this incident"""
        try:
            # Check severity threshold
            if not self._is_severity_higher_or_equal(incident.severity, rule.severity_threshold):
                return False

            # Check count threshold within time window
            recent_incidents = Incident.query.filter(
                Incident.session_id == incident.session_id,
                Incident.type == incident.type,
                Incident.timestamp >= incident.timestamp - timedelta(minutes=rule.time_window_minutes),
                Incident.id != incident.id  # Exclude current incident
            ).count()

            return recent_incidents >= rule.count_threshold - 1  # -1 because current incident counts

        except Exception as e:
            logger.error(f"Error checking alert trigger: {e}")
            return False

    def _is_severity_higher_or_equal(self, incident_severity: str, threshold_severity: str) -> bool:
        """Check if incident severity meets or exceeds threshold"""
        severity_order = {'low': 1, 'medium': 2, 'high': 3, 'critical': 4}
        incident_level = severity_order.get(incident_severity, 0)
        threshold_level = severity_order.get(threshold_severity, 0)
        return incident_level >= threshold_level

    def _generate_alert(self, incident: Incident, rule: AlertRule) -> Dict[str, Any]:
        """Generate alert for incident"""
        alert = {
            'alert_id': f"alert_{incident.id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
            'incident_id': incident.id,
            'session_id': incident.session_id,
            'user_id': incident.user_id,
            'type': incident.type,
            'severity': incident.severity,
            'title': self._get_alert_title(incident),
            'message': self._get_alert_message(incident),
            'timestamp': datetime.utcnow().isoformat(),
            'rule_applied': rule.incident_type,
            'requires_action': incident.severity in ['high', 'critical']
        }

        # Log alert generation
        logger.info(f"Alert generated: {alert['alert_id']} for incident {incident.id}")

        return alert

    def _get_alert_title(self, incident: Incident) -> str:
        """Get alert title based on incident type"""
        titles = {
            'no_face': 'No Face Detected',
            'multiple_faces': 'Multiple Faces Detected',
            'face_mismatch': 'Face Recognition Mismatch',
            'face_obscured': 'Face Obscured',
            'looking_away': 'Looking Away',
            'unauthorized_object': 'Unauthorized Object',
            'suspicious_behavior': 'Suspicious Behavior',
            'connection_lost': 'Connection Lost',
            'system_error': 'System Error'
        }
        return titles.get(incident.type, 'Unknown Incident')

    def _get_alert_message(self, incident: Incident) -> str:
        """Get alert message based on incident details"""
        messages = {
            'no_face': f'No face detected for user. Current confidence: {incident.confidence_score or 0:.2f}',
            'multiple_faces': f'Multiple faces detected in the monitoring frame.',
            'face_mismatch': f'Face verification failed. Match confidence: {incident.confidence_score or 0:.2f}',
            'face_obscured': f'Face appears to be obscured or covered.',
            'looking_away': f'User appears to be looking away from the screen.',
            'unauthorized_object': f'Unauthorized object detected in the monitoring area.',
            'suspicious_behavior': f'Suspicious behavior detected during exam.',
            'connection_lost': f'WebSocket connection lost with user.',
            'system_error': f'System error occurred during monitoring.'
        }

        base_message = messages.get(incident.type, 'Incident detected during exam monitoring.')

        # Add incident description if available
        if incident.description:
            base_message += f" Details: {incident.description}"

        return base_message

    def _check_escalation(self, incident: Incident) -> Dict[str, Any]:
        """Check if incident should be escalated"""
        try:
            escalation_info = {
                'should_escalate': False,
                'level': 0,
                'action': None,
                'reason': ''
            }

            # Check for critical incidents - immediate escalation
            if incident.severity == 'critical':
                escalation_info.update({
                    'should_escalate': True,
                    'level': 3,
                    'action': 'immediate_notification',
                    'reason': 'Critical incident detected'
                })
                return escalation_info

            # Check for repeated incidents
            recent_incidents = Incident.query.filter(
                Incident.session_id == incident.session_id,
                Incident.timestamp >= incident.timestamp - timedelta(minutes=30),
                Incident.is_resolved == False
            ).count()

            if recent_incidents >= 5:
                escalation_info.update({
                    'should_escalate': True,
                    'level': 2,
                    'action': 'admin_notification',
                    'reason': f'Multiple incidents ({recent_incidents}) in 30 minutes'
                })
            elif recent_incidents >= 3:
                escalation_info.update({
                    'should_escalate': True,
                    'level': 1,
                    'action': 'increased_monitoring',
                    'reason': f'Multiple incidents ({recent_incidents}) in 30 minutes'
                })

            return escalation_info

        except Exception as e:
            logger.error(f"Error checking escalation: {e}")
            return {'should_escalate': False, 'level': 0, 'action': None, 'reason': str(e)}

    def _apply_auto_action(self, incident: Incident, rule: AlertRule) -> Optional[str]:
        """Apply automatic action based on rule"""
        try:
            if not rule.auto_action:
                return None

            action_map = {
                'warn': 'Warning sent to user',
                'notify': 'Notification sent to admins',
                'suspend': 'Session suspended pending review',
                'flag': 'Session flagged for review'
            }

            action_description = action_map.get(rule.auto_action, f'Auto-action: {rule.auto_action}')

            # Log auto-action
            logger.info(f"Auto-action applied for incident {incident.id}: {action_description}")

            return action_description

        except Exception as e:
            logger.error(f"Error applying auto-action: {e}")
            return None

    def _should_terminate_session(self, incident: Incident) -> bool:
        """Check if session should be terminated based on incident"""
        try:
            # Get max incidents threshold from system settings
            max_incidents = current_app.config.get('MAX_INCIDENTS_PER_SESSION', 10)

            # Count total incidents for session
            total_incidents = Incident.query.filter(
                Incident.session_id == incident.session_id,
                Incident.is_resolved == False
            ).count()

            # Count critical incidents
            critical_incidents = Incident.query.filter(
                Incident.session_id == incident.session_id,
                Incident.severity == 'critical',
                Incident.is_resolved == False
            ).count()

            # Termination conditions
            if total_incidents >= max_incidents:
                logger.info(f"Session {incident.session_id} terminated: max incidents ({max_incidents}) reached")
                return True

            if critical_incidents >= 3:
                logger.info(f"Session {incident.session_id} terminated: critical incidents ({critical_incidents}) threshold reached")
                return True

            # Multiple critical incidents in short time
            recent_critical = Incident.query.filter(
                Incident.session_id == incident.session_id,
                Incident.severity == 'critical',
                Incident.timestamp >= datetime.utcnow() - timedelta(minutes=10),
                Incident.is_resolved == False
            ).count()

            if recent_critical >= 2:
                logger.info(f"Session {incident.session_id} terminated: multiple critical incidents in short time")
                return True

            return False

        except Exception as e:
            logger.error(f"Error checking session termination: {e}")
            return False

    def _terminate_session(self, session_id: str) -> Optional[str]:
        """Terminate exam session"""
        try:
            session = ExamSession.query.get(session_id)
            if not session:
                return None

            session.terminate('Auto-termination due to multiple violations')
            db.session.commit()

            return f"Session {session_id} terminated due to multiple violations"

        except Exception as e:
            logger.error(f"Error terminating session {session_id}: {e}")
            db.session.rollback()
            return None

    def get_alert_statistics(self, start_date: Optional[datetime] = None,
                           end_date: Optional[datetime] = None) -> Dict[str, Any]:
        """Get alert statistics for date range"""
        try:
            query = Incident.query

            if start_date:
                query = query.filter(Incident.timestamp >= start_date)
            if end_date:
                query = query.filter(Incident.timestamp <= end_date)

            incidents = query.all()

            stats = {
                'total_incidents': len(incidents),
                'incidents_by_type': {},
                'incidents_by_severity': {},
                'incidents_by_hour': {},
                'resolved_incidents': 0,
                'false_positives': 0,
                'escalation_rate': 0.0
            }

            for incident in incidents:
                # Count by type
                incident_type = incident.type or 'unknown'
                stats['incidents_by_type'][incident_type] = stats['incidents_by_type'].get(incident_type, 0) + 1

                # Count by severity
                severity = incident.severity or 'unknown'
                stats['incidents_by_severity'][severity] = stats['incidents_by_severity'].get(severity, 0) + 1

                # Count by hour
                hour = incident.timestamp.hour
                stats['incidents_by_hour'][hour] = stats['incidents_by_hour'].get(hour, 0) + 1

                # Count resolved and false positives
                if incident.is_resolved:
                    stats['resolved_incidents'] += 1
                if incident.false_positive:
                    stats['false_positives'] += 1

            # Calculate escalation rate (high + critical / total)
            high_critical = stats['incidents_by_severity'].get('high', 0) + stats['incidents_by_severity'].get('critical', 0)
            if stats['total_incidents'] > 0:
                stats['escalation_rate'] = round((high_critical / stats['total_incidents']) * 100, 2)

            return stats

        except Exception as e:
            logger.error(f"Error getting alert statistics: {e}")
            return {}

    def update_rules(self, new_rules: Dict[str, Dict[str, Any]]) -> bool:
        """Update alert rules"""
        try:
            for rule_name, rule_config in new_rules.items():
                if rule_name in self.rules:
                    rule = self.rules[rule_name]
                    rule.severity_threshold = rule_config.get('severity_threshold', rule.severity_threshold)
                    rule.count_threshold = rule_config.get('count_threshold', rule.count_threshold)
                    rule.time_window_minutes = rule_config.get('time_window_minutes', rule.time_window_minutes)
                    rule.auto_action = rule_config.get('auto_action', rule.auto_action)

            logger.info("Alert rules updated successfully")
            return True

        except Exception as e:
            logger.error(f"Error updating alert rules: {e}")
            return False