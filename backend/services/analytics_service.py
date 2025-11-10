"""Analytics service for system performance and user behavior analysis"""

import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from collections import defaultdict

from flask import current_app

from backend.app import db
from backend.models.user import User
from backend.models.exam import ExamSession
from backend.models.incident import Incident

logger = logging.getLogger(__name__)

@dataclass
class AnalyticsMetric:
    """Analytics metric data structure"""
    name: str
    value: float
    timestamp: datetime
    metadata: Dict[str, Any] = None

class AnalyticsService:
    """Service for generating analytics and insights"""

    def __init__(self):
        """Initialize analytics service"""
        self.cache = {}
        self.cache_ttl = 300  # 5 minutes

    def get_user_analytics(self, user_id: str, days: int = 30) -> Dict[str, Any]:
        """Get comprehensive analytics for a specific user"""
        try:
            start_date = datetime.utcnow() - timedelta(days=days)
            end_date = datetime.utcnow()

            user = User.query.get(user_id)
            if not user:
                return {'error': 'User not found'}

            # Session analytics
            session_analytics = self._analyze_user_sessions(user_id, start_date, end_date)

            # Incident analytics
            incident_analytics = self._analyze_user_incidents(user_id, start_date, end_date)

            # Performance analytics
            performance_analytics = self._analyze_user_performance(user_id, start_date, end_date)

            # Behavior analytics
            behavior_analytics = self._analyze_user_behavior(user_id, start_date, end_date)

            analytics = {
                'user_info': {
                    'id': user.id,
                    'name': user.name,
                    'email': user.email,
                    'student_id': user.student_id,
                    'member_since': user.created_at.isoformat()
                },
                'period': {
                    'start_date': start_date.isoformat(),
                    'end_date': end_date.isoformat(),
                    'days': days
                },
                'session_analytics': session_analytics,
                'incident_analytics': incident_analytics,
                'performance_analytics': performance_analytics,
                'behavior_analytics': behavior_analytics,
                'generated_at': datetime.utcnow().isoformat()
            }

            return analytics

        except Exception as e:
            logger.error(f"Error generating user analytics: {e}")
            return {'error': str(e)}

    def get_system_analytics(self, days: int = 30) -> Dict[str, Any]:
        """Get system-wide analytics"""
        try:
            start_date = datetime.utcnow() - timedelta(days=days)
            end_date = datetime.utcnow()

            # User analytics
            user_analytics = self._analyze_system_users(start_date, end_date)

            # Session analytics
            session_analytics = self._analyze_system_sessions(start_date, end_date)

            # Incident analytics
            incident_analytics = self._analyze_system_incidents(start_date, end_date)

            # Performance analytics
            performance_analytics = self._analyze_system_performance(start_date, end_date)

            # Trend analytics
            trend_analytics = self._analyze_system_trends(start_date, end_date)

            analytics = {
                'period': {
                    'start_date': start_date.isoformat(),
                    'end_date': end_date.isoformat(),
                    'days': days
                },
                'user_analytics': user_analytics,
                'session_analytics': session_analytics,
                'incident_analytics': incident_analytics,
                'performance_analytics': performance_analytics,
                'trend_analytics': trend_analytics,
                'generated_at': datetime.utcnow().isoformat()
            }

            return analytics

        except Exception as e:
            logger.error(f"Error generating system analytics: {e}")
            return {'error': str(e)}

    def _analyze_user_sessions(self, user_id: str, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Analyze user's exam sessions"""
        sessions = ExamSession.query.filter(
            ExamSession.user_id == user_id,
            ExamSession.created_at.between(start_date, end_date)
        ).all()

        if not sessions:
            return {
                'total_sessions': 0,
                'completion_rate': 0,
                'average_duration': 0,
                'daily_distribution': {}
            }

        total_sessions = len(sessions)
        completed_sessions = len([s for s in sessions if s.status == 'completed'])
        terminated_sessions = len([s for s in sessions if s.status == 'terminated'])

        # Calculate durations
        durations = []
        for session in sessions:
            if session.end_time:
                duration = (session.end_time - session.start_time).total_seconds() / 60
                durations.append(duration)

        avg_duration = sum(durations) / len(durations) if durations else 0

        # Daily distribution
        daily_dist = defaultdict(int)
        for session in sessions:
            day = session.created_at.strftime('%Y-%m-%d')
            daily_dist[day] += 1

        return {
            'total_sessions': total_sessions,
            'completed_sessions': completed_sessions,
            'terminated_sessions': terminated_sessions,
            'completion_rate': round((completed_sessions / total_sessions) * 100, 2),
            'termination_rate': round((terminated_sessions / total_sessions) * 100, 2),
            'average_duration_minutes': round(avg_duration, 2),
            'total_frames_processed': sum(s.frames_processed or 0 for s in sessions),
            'average_verification_score': round(
                sum(s.verification_score or 0 for s in sessions) / total_sessions, 3
            ),
            'daily_distribution': dict(daily_dist)
        }

    def _analyze_user_incidents(self, user_id: str, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Analyze user's incidents"""
        incidents = Incident.query.filter(
            Incident.user_id == user_id,
            Incident.timestamp.between(start_date, end_date)
        ).all()

        if not incidents:
            return {
                'total_incidents': 0,
                'severity_distribution': {},
                'type_distribution': {}
            }

        # Severity distribution
        severity_dist = defaultdict(int)
        type_dist = defaultdict(int)
        resolved_count = 0

        for incident in incidents:
            severity_dist[incident.severity] += 1
            type_dist[incident.type] += 1
            if incident.is_resolved:
                resolved_count += 1

        return {
            'total_incidents': len(incidents),
            'resolved_incidents': resolved_count,
            'unresolved_incidents': len(incidents) - resolved_count,
            'resolution_rate': round((resolved_count / len(incidents)) * 100, 2),
            'severity_distribution': dict(severity_dist),
            'type_distribution': dict(type_dist),
            'average_confidence_score': round(
                sum(i.confidence_score or 0 for i in incidents) / len(incidents), 3
            )
        }

    def _analyze_user_performance(self, user_id: str, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Analyze user's performance metrics"""
        sessions = ExamSession.query.filter(
            ExamSession.user_id == user_id,
            ExamSession.created_at.between(start_date, end_date),
            ExamSession.verification_score.isnot(None)
        ).all()

        if not sessions:
            return {
                'average_verification_score': 0,
                'verification_trend': 'stable',
                'face_recognition_reliability': 0
            }

        verification_scores = [s.verification_score for s in sessions]
        avg_score = sum(verification_scores) / len(verification_scores)

        # Calculate trend
        if len(verification_scores) >= 2:
            recent_avg = sum(verification_scores[-5:]) / min(5, len(verification_scores))
            earlier_avg = sum(verification_scores[:5]) / min(5, len(verification_scores))

            if recent_avg > earlier_avg + 0.1:
                trend = 'improving'
            elif recent_avg < earlier_avg - 0.1:
                trend = 'declining'
            else:
                trend = 'stable'
        else:
            trend = 'insufficient_data'

        # Calculate reliability (percentage of successful verifications)
        successful_verifications = len([s for s in sessions if s.verification_score > 0.6])
        reliability = (successful_verifications / len(sessions)) * 100

        return {
            'average_verification_score': round(avg_score, 3),
            'verification_trend': trend,
            'face_recognition_reliability': round(reliability, 2),
            'highest_verification_score': round(max(verification_scores), 3),
            'lowest_verification_score': round(min(verification_scores), 3),
            'total_verified_sessions': len(sessions)
        }

    def _analyze_user_behavior(self, user_id: str, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Analyze user behavior patterns"""
        incidents = Incident.query.filter(
            Incident.user_id == user_id,
            Incident.timestamp.between(start_date, end_date)
        ).all()

        # Peak incident times
        hourly_dist = defaultdict(int)
        daily_dist = defaultdict(int)

        for incident in incidents:
            hour = incident.timestamp.hour
            day = incident.timestamp.strftime('%A')
            hourly_dist[hour] += 1
            daily_dist[day] += 1

        # Most common incident types
        type_counts = defaultdict(int)
        for incident in incidents:
            type_counts[incident.type] += 1

        # Behavior risk score
        critical_incidents = len([i for i in incidents if i.severity == 'critical'])
        high_incidents = len([i for i in incidents if i.severity == 'high'])
        total_incidents = len(incidents)

        risk_score = 0
        if total_incidents > 0:
            risk_score = ((critical_incidents * 4) + (high_incidents * 2) + (total_incidents - critical_incidents - high_incidents)) / total_incidents
            risk_score = min(10, risk_score * 2)  # Normalize to 0-10 scale

        return {
            'peak_incident_hours': dict(hourly_dist),
            'peak_incident_days': dict(daily_dist),
            'most_common_incident_types': sorted(type_counts.items(), key=lambda x: x[1], reverse=True)[:5],
            'behavior_risk_score': round(risk_score, 2),
            'incident_frequency': round(total_incidents / ((end_date - start_date).days or 1), 2)
        }

    def _analyze_system_users(self, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Analyze system-wide user metrics"""
        # User registration trends
        new_users = User.query.filter(
            User.created_at.between(start_date, end_date)
        ).count()

        active_users = db.session.query(User.id).filter(
            User.last_login.between(start_date, end_date),
            User.is_active == True
        ).count()

        total_users = User.query.count()
        admin_users = User.query.filter_by(is_admin=True).count()

        return {
            'total_users': total_users,
            'admin_users': admin_users,
            'new_users': new_users,
            'active_users': active_users,
            'user_growth_rate': round((new_users / max(total_users - new_users, 1)) * 100, 2),
            'activity_rate': round((active_users / max(total_users, 1)) * 100, 2)
        }

    def _analyze_system_sessions(self, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Analyze system-wide session metrics"""
        sessions = ExamSession.query.filter(
            ExamSession.created_at.between(start_date, end_date)
        ).all()

        if not sessions:
            return {
                'total_sessions': 0,
                'completion_rate': 0,
                'average_duration': 0
            }

        total_sessions = len(sessions)
        completed_sessions = len([s for s in sessions if s.status == 'completed'])
        terminated_sessions = len([s for s in sessions if s.status == 'terminated'])
        active_sessions = len([s for s in sessions if s.status == 'active'])

        return {
            'total_sessions': total_sessions,
            'completed_sessions': completed_sessions,
            'terminated_sessions': terminated_sessions,
            'active_sessions': active_sessions,
            'completion_rate': round((completed_sessions / total_sessions) * 100, 2),
            'termination_rate': round((terminated_sessions / total_sessions) * 100, 2),
            'average_duration_minutes': round(
                sum(s.get_session_duration() for s in sessions) / total_sessions, 2
            ),
            'total_frames_processed': sum(s.frames_processed or 0 for s in sessions)
        }

    def _analyze_system_incidents(self, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Analyze system-wide incident metrics"""
        incidents = Incident.query.filter(
            Incident.timestamp.between(start_date, end_date)
        ).all()

        if not incidents:
            return {
                'total_incidents': 0,
                'severity_distribution': {},
                'type_distribution': {}
            }

        severity_dist = defaultdict(int)
        type_dist = defaultdict(int)
        resolved_count = 0

        for incident in incidents:
            severity_dist[incident.severity] += 1
            type_dist[incident.type] += 1
            if incident.is_resolved:
                resolved_count += 1

        return {
            'total_incidents': len(incidents),
            'resolved_incidents': resolved_count,
            'unresolved_incidents': len(incidents) - resolved_count,
            'resolution_rate': round((resolved_count / len(incidents)) * 100, 2),
            'severity_distribution': dict(severity_dist),
            'type_distribution': dict(type_dist),
            'incidents_per_session': round(len(incidents) / max(len(ExamSession.query.filter(
                ExamSession.created_at.between(start_date, end_date)
            ).all()), 1), 2)
        }

    def _analyze_system_performance(self, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Analyze system performance metrics"""
        sessions_with_verification = ExamSession.query.filter(
            ExamSession.created_at.between(start_date, end_date),
            ExamSession.verification_score.isnot(None)
        ).all()

        if sessions_with_verification:
            verification_scores = [s.verification_score for s in sessions_with_verification]
            avg_verification_score = sum(verification_scores) / len(verification_scores)

            # Calculate success rate (scores > 0.6)
            successful_verifications = len([s for s in verification_scores if s > 0.6])
            success_rate = (successful_verifications / len(verification_scores)) * 100
        else:
            avg_verification_score = 0
            success_rate = 0

        return {
            'average_verification_score': round(avg_verification_score, 3),
            'verification_success_rate': round(success_rate, 2),
            'total_processed_frames': sum(s.frames_processed or 0 for s in sessions_with_verification),
            'average_frames_per_session': round(
                sum(s.frames_processed or 0 for s in sessions_with_verification) / max(len(sessions_with_verification), 1), 2
            )
        }

    def _analyze_system_trends(self, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Analyze system trends over time"""
        # Daily trends
        daily_data = defaultdict(lambda: {'sessions': 0, 'incidents': 0, 'users': set()})

        sessions = ExamSession.query.filter(
            ExamSession.created_at.between(start_date, end_date)
        ).all()

        for session in sessions:
            day = session.created_at.date()
            daily_data[day]['sessions'] += 1
            daily_data[day]['users'].add(session.user_id)

        incidents = Incident.query.filter(
            Incident.timestamp.between(start_date, end_date)
        ).all()

        for incident in incidents:
            day = incident.timestamp.date()
            daily_data[day]['incidents'] += 1

        # Convert to serializable format
        daily_trends = []
        for day in sorted(daily_data.keys()):
            daily_trends.append({
                'date': day.isoformat(),
                'sessions': daily_data[day]['sessions'],
                'incidents': daily_data[day]['incidents'],
                'unique_users': len(daily_data[day]['users'])
            })

        return {
            'daily_trends': daily_trends,
            'peak_day': max(daily_trends, key=lambda x: x['sessions']) if daily_trends else None,
            'trend_summary': {
                'total_days': len(daily_trends),
                'average_daily_sessions': round(sum(d['sessions'] for d in daily_trends) / len(daily_trends), 2) if daily_trends else 0,
                'average_daily_incidents': round(sum(d['incidents'] for d in daily_trends) / len(daily_trends), 2) if daily_trends else 0
            }
        }

    def generate_insights(self, analytics_data: Dict[str, Any]) -> List[str]:
        """Generate actionable insights from analytics data"""
        insights = []

        try:
            if 'session_analytics' in analytics_data:
                session_data = analytics_data['session_analytics']
                completion_rate = session_data.get('completion_rate', 0)

                if completion_rate < 70:
                    insights.append("Low exam completion rate detected. Consider reviewing system reliability or user guidance.")
                elif completion_rate > 95:
                    insights.append("Excellent exam completion rate. System is performing well.")

                termination_rate = session_data.get('termination_rate', 0)
                if termination_rate > 20:
                    insights.append("High exam termination rate. Review incident patterns and user support.")

            if 'incident_analytics' in analytics_data:
                incident_data = analytics_data['incident_analytics']
                total_incidents = incident_data.get('total_incidents', 0)

                if total_incidents > 0:
                    severity_dist = incident_data.get('severity_distribution', {})
                    critical_count = severity_dist.get('critical', 0)

                    if critical_count > total_incidents * 0.1:
                        insights.append("High number of critical incidents. Review face recognition accuracy and user guidelines.")

                    resolution_rate = incident_data.get('resolution_rate', 0)
                    if resolution_rate < 80:
                        insights.append("Low incident resolution rate. Consider improving incident management workflow.")

            if 'performance_analytics' in analytics_data:
                perf_data = analytics_data['performance_analytics']
                avg_score = perf_data.get('average_verification_score', 0)

                if avg_score < 0.7:
                    insights.append("Low face verification scores. Consider improving lighting conditions or face enrollment quality.")
                elif avg_score > 0.9:
                    insights.append("Excellent face verification performance. Recognition system is highly accurate.")

        except Exception as e:
            logger.error(f"Error generating insights: {e}")
            insights.append("Unable to generate insights due to data processing error.")

        return insights