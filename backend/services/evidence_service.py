"""Evidence service for managing incident evidence collection and storage"""

import logging
import json
import cv2
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Tuple

from flask import current_app

from backend.app import db
from backend.models.incident import Incident
from backend.services.storage_service import StorageService

logger = logging.getLogger(__name__)

class EvidenceService:
    """Service for managing incident evidence collection and storage"""

    def __init__(self):
        """Initialize evidence service"""
        self.storage_service = StorageService()
        self.frame_buffer = {}  # Temporary frame buffer for video context
        self.max_buffer_size = 10  # Keep last 10 frames per session

    def capture_evidence(self, session_id: str, incident_id: str,
                        current_frame: bytes, frame_metadata: Dict[str, Any]) -> Optional[str]:
        """Capture and store evidence for an incident"""
        try:
            # Create evidence package
            evidence_package = {
                'incident_id': incident_id,
                'session_id': session_id,
                'timestamp': datetime.utcnow().isoformat(),
                'current_frame': current_frame,
                'frame_metadata': frame_metadata,
                'context_frames': self._get_context_frames(session_id),
                'system_state': self._capture_system_state(session_id)
            }

            # Save primary evidence image
            evidence_path = self.storage_service.save_evidence_image(
                session_id,
                incident_id,
                current_frame,
                evidence_package
            )

            if evidence_path:
                # Save metadata file
                self._save_evidence_metadata(incident_id, evidence_package)

                # Add frame to buffer for future context
                self._add_frame_to_buffer(session_id, current_frame, frame_metadata)

                logger.info(f"Evidence captured for incident {incident_id}: {evidence_path}")
                return evidence_path

            return None

        except Exception as e:
            logger.error(f"Error capturing evidence for incident {incident_id}: {e}")
            return None

    def _get_context_frames(self, session_id: str) -> List[Dict[str, Any]]:
        """Get context frames from buffer"""
        try:
            return self.frame_buffer.get(session_id, [])
        except Exception as e:
            logger.error(f"Error getting context frames: {e}")
            return []

    def _capture_system_state(self, session_id: str) -> Dict[str, Any]:
        """Capture current system state"""
        try:
            # Get session information
            from backend.models.exam import ExamSession
            session = ExamSession.query.get(session_id)

            system_state = {
                'timestamp': datetime.utcnow().isoformat(),
                'session_info': {
                    'session_id': session_id,
                    'frames_processed': session.frames_processed if session else 0,
                    'verification_score': float(session.verification_score) if session and session.verification_score else 0.0,
                    'duration_minutes': session.get_session_duration() if session else 0
                },
                'system_resources': self._get_system_resources(),
                'network_info': self._get_network_info()
            }

            return system_state

        except Exception as e:
            logger.error(f"Error capturing system state: {e}")
            return {'error': str(e), 'timestamp': datetime.utcnow().isoformat()}

    def _get_system_resources(self) -> Dict[str, Any]:
        """Get current system resource usage"""
        try:
            import psutil

            return {
                'cpu_percent': psutil.cpu_percent(interval=1),
                'memory_percent': psutil.virtual_memory().percent,
                'disk_usage': psutil.disk_usage('/').percent,
                'process_count': len(psutil.pids()),
                'timestamp': datetime.utcnow().isoformat()
            }

        except ImportError:
            # psutil not available, return basic info
            return {
                'cpu_percent': 0,
                'memory_percent': 0,
                'disk_usage': 0,
                'process_count': 0,
                'timestamp': datetime.utcnow().isoformat(),
                'note': 'psutil not available'
            }
        except Exception as e:
            logger.error(f"Error getting system resources: {e}")
            return {'error': str(e)}

    def _get_network_info(self) -> Dict[str, Any]:
        """Get network information"""
        try:
            import socket

            hostname = socket.gethostname()
            local_ip = socket.gethostbyname(hostname)

            return {
                'hostname': hostname,
                'local_ip': local_ip,
                'timestamp': datetime.utcnow().isoformat()
            }

        except Exception as e:
            logger.error(f"Error getting network info: {e}")
            return {'error': str(e), 'timestamp': datetime.utcnow().isoformat()}

    def _add_frame_to_buffer(self, session_id: str, frame_data: bytes, metadata: Dict[str, Any]):
        """Add frame to buffer for context"""
        try:
            if session_id not in self.frame_buffer:
                self.frame_buffer[session_id] = []

            # Create frame entry
            frame_entry = {
                'timestamp': datetime.utcnow().isoformat(),
                'frame_data': frame_data,
                'metadata': metadata
            }

            # Add to buffer
            self.frame_buffer[session_id].append(frame_entry)

            # Maintain buffer size
            if len(self.frame_buffer[session_id]) > self.max_buffer_size:
                self.frame_buffer[session_id] = self.frame_buffer[session_id][-self.max_buffer_size:]

        except Exception as e:
            logger.error(f"Error adding frame to buffer: {e}")

    def _save_evidence_metadata(self, incident_id: str, evidence_package: Dict[str, Any]):
        """Save detailed evidence metadata"""
        try:
            # Create metadata file path
            metadata_path = self.storage_service.evidence_folder / f"metadata_{incident_id}.json"
            metadata_path.parent.mkdir(parents=True, exist_ok=True)

            # Prepare metadata for storage (exclude large binary data)
            metadata = {
                'incident_id': incident_id,
                'session_id': evidence_package['session_id'],
                'timestamp': evidence_package['timestamp'],
                'frame_metadata': evidence_package['frame_metadata'],
                'system_state': evidence_package['system_state'],
                'context_frames_count': len(evidence_package['context_frames']),
                'evidence_processed_at': datetime.utcnow().isoformat()
            }

            # Save metadata
            with open(metadata_path, 'w') as f:
                json.dump(metadata, f, indent=2, default=str)

            logger.info(f"Evidence metadata saved for incident {incident_id}")

        except Exception as e:
            logger.error(f"Error saving evidence metadata: {e}")

    def create_evidence_report(self, incident_id: str) -> Optional[Dict[str, Any]]:
        """Create comprehensive evidence report for incident"""
        try:
            incident = Incident.query.get(incident_id)
            if not incident:
                return None

            # Load evidence metadata
            metadata = self._load_evidence_metadata(incident_id)
            if not metadata:
                metadata = {}

            # Generate analysis report
            report = {
                'incident_info': {
                    'id': incident.id,
                    'type': incident.type,
                    'severity': incident.severity,
                    'confidence_score': float(incident.confidence_score) if incident.confidence_score else 0.0,
                    'timestamp': incident.timestamp.isoformat(),
                    'description': incident.description
                },
                'evidence_summary': {
                    'evidence_image_path': incident.evidence_image_path,
                    'evidence_available': bool(incident.evidence_image_path),
                    'metadata_available': bool(metadata)
                },
                'analysis': self._analyze_evidence(incident, metadata),
                'generated_at': datetime.utcnow().isoformat()
            }

            return report

        except Exception as e:
            logger.error(f"Error creating evidence report for incident {incident_id}: {e}")
            return None

    def _load_evidence_metadata(self, incident_id: str) -> Optional[Dict[str, Any]]:
        """Load evidence metadata from file"""
        try:
            metadata_path = self.storage_service.evidence_folder / f"metadata_{incident_id}.json"
            if metadata_path.exists():
                with open(metadata_path, 'r') as f:
                    return json.load(f)
            return None

        except Exception as e:
            logger.error(f"Error loading evidence metadata: {e}")
            return None

    def _analyze_evidence(self, incident: Incident, metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze evidence and provide insights"""
        try:
            analysis = {
                'incident_patterns': [],
                'technical_analysis': {},
                'recommendations': []
            }

            # Load and analyze evidence image if available
            if incident.evidence_image_path:
                image_analysis = self._analyze_evidence_image(incident.evidence_image_path)
                analysis['technical_analysis'].update(image_analysis)

            # Add metadata analysis
            if metadata:
                analysis['metadata_analysis'] = {
                    'system_resources_at_incident': metadata.get('system_state', {}),
                    'context_frames_available': metadata.get('context_frames_count', 0),
                    'frame_quality_score': self._assess_frame_quality(metadata.get('frame_metadata', {}))
                }

            # Generate recommendations based on incident type
            recommendations = self._generate_recommendations(incident, analysis)
            analysis['recommendations'] = recommendations

            return analysis

        except Exception as e:
            logger.error(f"Error analyzing evidence: {e}")
            return {'error': str(e)}

    def _analyze_evidence_image(self, image_path: str) -> Dict[str, Any]:
        """Analyze evidence image for technical details"""
        try:
            # Get full file path
            full_path = self.storage_service.get_file_path(image_path)
            if not full_path:
                return {'error': 'Evidence image not found'}

            # Read image
            image_data = self.storage_service.read_file(image_path)
            if not image_data:
                return {'error': 'Failed to read evidence image'}

            # Convert to numpy array
            nparr = np.frombuffer(image_data, np.uint8)
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            if image is None:
                return {'error': 'Invalid image format'}

            # Analyze image properties
            height, width, channels = image.shape
            file_size_mb = len(image_data) / (1024 * 1024)

            # Calculate basic image statistics
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            brightness = np.mean(gray)
            contrast = np.std(gray)

            # Edge detection for quality assessment
            edges = cv2.Canny(gray, 50, 150)
            edge_density = np.sum(edges > 0) / (width * height)

            return {
                'image_properties': {
                    'width': width,
                    'height': height,
                    'channels': channels,
                    'file_size_mb': round(file_size_mb, 2)
                },
                'quality_metrics': {
                    'brightness': round(brightness, 2),
                    'contrast': round(contrast, 2),
                    'edge_density': round(edge_density, 4),
                    'quality_score': self._calculate_image_quality(brightness, contrast, edge_density)
                }
            }

        except Exception as e:
            logger.error(f"Error analyzing evidence image: {e}")
            return {'error': str(e)}

    def _calculate_image_quality(self, brightness: float, contrast: float, edge_density: float) -> float:
        """Calculate overall image quality score"""
        try:
            # Normalize metrics to 0-1 range
            brightness_score = 1.0 - abs(brightness - 128) / 128  # Ideal brightness around 128
            contrast_score = min(contrast / 50, 1.0)  # Good contrast above 50
            edge_score = min(edge_density * 20, 1.0)  # Scale edge density

            # Weighted average
            quality_score = (brightness_score * 0.3 + contrast_score * 0.3 + edge_score * 0.4)

            return round(max(0.0, min(1.0, quality_score)), 3)

        except Exception as e:
            logger.error(f"Error calculating image quality: {e}")
            return 0.0

    def _assess_frame_quality(self, frame_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Assess frame quality from metadata"""
        try:
            quality_assessment = {
                'overall_score': 0.5,  # Default score
                'factors': {},
                'issues': []
            }

            # Check face detection quality
            if 'faces_detected' in frame_metadata:
                faces_count = frame_metadata['faces_detected']
                if faces_count == 0:
                    quality_assessment['issues'].append('No faces detected')
                    quality_assessment['factors']['face_detection'] = 0.0
                elif faces_count == 1:
                    quality_assessment['factors']['face_detection'] = 1.0
                else:
                    quality_assessment['issues'].append(f'Multiple faces detected: {faces_count}')
                    quality_assessment['factors']['face_detection'] = 0.5

            # Check face recognition confidence
            if 'confidence' in frame_metadata:
                confidence = frame_metadata['confidence']
                quality_assessment['factors']['recognition_confidence'] = confidence
                if confidence < 0.3:
                    quality_assessment['issues'].append('Low recognition confidence')

            # Calculate overall score
            if quality_assessment['factors']:
                quality_assessment['overall_score'] = sum(quality_assessment['factors'].values()) / len(quality_assessment['factors'])

            return quality_assessment

        except Exception as e:
            logger.error(f"Error assessing frame quality: {e}")
            return {'overall_score': 0.0, 'error': str(e)}

    def _generate_recommendations(self, incident: Incident, analysis: Dict[str, Any]) -> List[str]:
        """Generate recommendations based on incident analysis"""
        recommendations = []

        try:
            # Base recommendations by incident type
            type_recommendations = {
                'no_face': [
                    'Check webcam positioning and lighting',
                    'Ensure user is facing the camera',
                    'Verify webcam is functioning properly'
                ],
                'multiple_faces': [
                    'Ask user to remove other people from the room',
                    'Check for reflective surfaces',
                    'Verify camera angle to avoid multiple faces'
                ],
                'face_mismatch': [
                    'Verify user identity manually',
                    'Check lighting conditions',
                    'Consider re-enrollment if consistent issues'
                ],
                'face_obscured': [
                    'Ask user to remove face coverings',
                    'Check for masks or sunglasses',
                    'Ensure proper lighting'
                ]
            }

            recommendations.extend(type_recommendations.get(incident.type, []))

            # Add technical recommendations based on analysis
            technical_analysis = analysis.get('technical_analysis', {})
            if 'quality_metrics' in technical_analysis:
                quality = technical_analysis['quality_metrics']
                if quality.get('brightness', 128) < 50:
                    recommendations.append('Improve lighting conditions')
                if quality.get('contrast', 0) < 20:
                    recommendations.append('Improve camera positioning or lighting')
                if quality.get('quality_score', 0) < 0.3:
                    recommendations.append('Check camera quality and positioning')

            # Add system recommendations
            if 'metadata_analysis' in analysis:
                system_state = analysis['metadata_analysis'].get('system_resources_at_incident', {})
                if system_state.get('cpu_percent', 0) > 80:
                    recommendations.append('System resources were high during incident - consider system optimization')

        except Exception as e:
            logger.error(f"Error generating recommendations: {e}")

        return recommendations

    def cleanup_old_evidence(self, days_to_keep: int = 90) -> int:
        """Clean up old evidence files"""
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)
            deleted_count = 0

            # Clean up evidence images
            deleted_count += self.storage_service.cleanup_old_evidence()

            # Clean up metadata files
            for metadata_file in self.storage_service.evidence_folder.rglob('metadata_*.json'):
                if metadata_file.is_file():
                    file_time = datetime.fromtimestamp(metadata_file.stat().st_mtime)
                    if file_time < cutoff_date:
                        metadata_file.unlink()
                        deleted_count += 1

            # Clear old frame buffers
            for session_id in list(self.frame_buffer.keys()):
                if self.frame_buffer[session_id]:
                    oldest_frame = self.frame_buffer[session_id][0]
                    frame_time = datetime.fromisoformat(oldest_frame['timestamp'].replace('Z', '+00:00'))
                    if frame_time < cutoff_date:
                        del self.frame_buffer[session_id]

            logger.info(f"Cleaned up {deleted_count} old evidence files")
            return deleted_count

        except Exception as e:
            logger.error(f"Error cleaning up old evidence: {e}")
            return 0

    def get_evidence_statistics(self) -> Dict[str, Any]:
        """Get evidence storage and processing statistics"""
        try:
            stats = {
                'total_evidence_files': 0,
                'total_size_mb': 0,
                'buffer_size': len(self.frame_buffer),
                'oldest_evidence': None,
                'newest_evidence': None
            }

            # Count evidence files
            evidence_files = list(self.storage_service.evidence_folder.rglob('*'))
            image_files = [f for f in evidence_files if f.is_file() and f.suffix.lower() in ['.jpg', '.jpeg', '.png']]
            stats['total_evidence_files'] = len(image_files)

            # Calculate total size
            total_size = sum(f.stat().st_size for f in image_files)
            stats['total_size_mb'] = round(total_size / (1024 * 1024), 2)

            # Find oldest and newest evidence
            if image_files:
                file_times = [(f.stat().st_mtime, f) for f in image_files]
                oldest_time, oldest_file = min(file_times)
                newest_time, newest_file = max(file_times)

                stats['oldest_evidence'] = datetime.fromtimestamp(oldest_time).isoformat()
                stats['newest_evidence'] = datetime.fromtimestamp(newest_time).isoformat()

            return stats

        except Exception as e:
            logger.error(f"Error getting evidence statistics: {e}")
            return {}