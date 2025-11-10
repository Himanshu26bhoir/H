"""Face recognition service for real-time identity verification"""

import cv2
import numpy as np
import face_recognition
import logging
from typing import List, Tuple, Optional, Dict, Any
from datetime import datetime

from flask import current_app

logger = logging.getLogger(__name__)

class FaceRecognitionService:
    """Face recognition service using OpenCV and face_recognition library"""

    def __init__(self):
        """Initialize the face recognition service"""
        self.face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        self.profile_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_profileface.xml')

        # Configuration from app settings
        self.recognition_threshold = current_app.config.get('FACE_RECOGNITION_THRESHOLD', 0.6)
        self.frame_processing_size = (640, 480)
        self.min_face_size = (100, 100)

        # Performance optimization
        self.face_locations_tolerance = 0.6
        self.face_recognition_model = 'hog'  # Can be 'hog' or 'cnn'

        logger.info("Face recognition service initialized")

    def extract_face_encoding(self, image_data: bytes) -> Optional[np.ndarray]:
        """Extract face encoding from image data"""
        try:
            # Convert bytes to numpy array
            nparr = np.frombuffer(image_data, np.uint8)
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            if image is None:
                logger.error("Failed to decode image")
                return None

            # Convert BGR to RGB (face_recognition uses RGB)
            rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

            # Find face locations
            face_locations = face_recognition.face_locations(
                rgb_image,
                model=self.face_recognition_model
            )

            if not face_locations:
                logger.warning("No faces detected in image")
                return None

            if len(face_locations) > 1:
                logger.warning(f"Multiple faces detected ({len(face_locations)}), using the first one")

            # Extract face encoding from the first face
            face_encodings = face_recognition.face_encodings(rgb_image, face_locations)

            if not face_encodings:
                logger.error("Failed to extract face encoding")
                return None

            return face_encodings[0]

        except Exception as e:
            logger.error(f"Face encoding extraction failed: {e}")
            return None

    def detect_faces(self, image_data: bytes) -> List[Dict[str, Any]]:
        """Detect faces in image and return bounding boxes"""
        try:
            # Convert bytes to numpy array
            nparr = np.frombuffer(image_data, np.uint8)
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            if image is None:
                return []

            # Resize for performance
            height, width = image.shape[:2]
            if width > self.frame_processing_size[0] or height > self.frame_processing_size[1]:
                scale = min(
                    self.frame_processing_size[0] / width,
                    self.frame_processing_size[1] / height
                )
                new_width = int(width * scale)
                new_height = int(height * scale)
                image = cv2.resize(image, (new_width, new_height))

            # Convert to grayscale for detection
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

            # Apply histogram equalization for better detection
            gray = cv2.equalizeHist(gray)

            # Detect faces using Haar cascade
            faces = self.face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=self.min_face_size,
                flags=cv2.CASCADE_SCALE_IMAGE
            )

            # Convert to list of face detections
            face_detections = []
            for (x, y, w, h) in faces:
                # Scale back to original image size if resized
                if width != image.shape[1] or height != image.shape[0]:
                    scale_x = width / image.shape[1]
                    scale_y = height / image.shape[0]
                    x = int(x * scale_x)
                    y = int(y * scale_y)
                    w = int(w * scale_x)
                    h = int(h * scale_y)

                face_detections.append({
                    'x': x,
                    'y': y,
                    'width': w,
                    'height': h,
                    'confidence': 1.0,  # Haar cascade doesn't provide confidence
                    'center_x': x + w // 2,
                    'center_y': y + h // 2
                })

            return face_detections

        except Exception as e:
            logger.error(f"Face detection failed: {e}")
            return []

    def compare_faces(self, face_encoding: np.ndarray, known_encodings: List[np.ndarray]) -> Tuple[bool, float, List[float]]:
        """Compare face encoding against known face encodings"""
        try:
            if not known_encodings:
                return False, 0.0, []

            # Calculate face distances
            face_distances = face_recognition.face_distance(known_encodings, face_encoding)

            # Find the best match
            best_distance = min(face_distances) if face_distances.size > 0 else 1.0

            # Convert distance to confidence score (0-1)
            confidence = 1.0 - best_distance

            # Determine if it's a match based on threshold
            is_match = confidence >= self.recognition_threshold

            return is_match, confidence, face_distances.tolist()

        except Exception as e:
            logger.error(f"Face comparison failed: {e}")
            return False, 0.0, []

    def verify_face(self, image_data: bytes, known_encodings: List[np.ndarray]) -> Dict[str, Any]:
        """Verify face against known encodings with detailed results"""
        try:
            # Extract face encoding from current frame
            current_encoding = self.extract_face_encoding(image_data)
            if current_encoding is None:
                return {
                    'verified': False,
                    'confidence': 0.0,
                    'error': 'No face detected',
                    'faces_detected': 0,
                    'timestamp': datetime.utcnow().isoformat()
                }

            # Compare with known encodings
            is_match, confidence, distances = self.compare_faces(current_encoding, known_encodings)

            # Detect all faces in the image
            faces = self.detect_faces(image_data)

            result = {
                'verified': is_match,
                'confidence': confidence,
                'match_percentage': confidence * 100,
                'faces_detected': len(faces),
                'timestamp': datetime.utcnow().isoformat(),
                'distances': distances
            }

            # Add face detection details
            if faces:
                result['face_locations'] = faces

            return result

        except Exception as e:
            logger.error(f"Face verification failed: {e}")
            return {
                'verified': False,
                'confidence': 0.0,
                'error': str(e),
                'faces_detected': 0,
                'timestamp': datetime.utcnow().isoformat()
            }

    def analyze_frame(self, image_data: bytes, user_encodings: List[np.ndarray]) -> Dict[str, Any]:
        """Perform complete frame analysis for exam monitoring"""
        try:
            analysis = {
                'timestamp': datetime.utcnow().isoformat(),
                'face_analysis': {},
                'incidents': []
            }

            # Detect faces
            faces = self.detect_faces(image_data)
            face_count = len(faces)

            # Face analysis
            face_analysis = {
                'faces_detected': face_count,
                'face_locations': faces,
                'primary_face_detected': face_count > 0
            }

            # Perform face verification if faces are detected
            if face_count == 1 and user_encodings:
                verification_result = self.verify_face(image_data, user_encodings)
                face_analysis.update(verification_result)

                # Check for face mismatch
                if not verification_result['verified']:
                    analysis['incidents'].append({
                        'type': 'face_mismatch',
                        'severity': self._calculate_severity_from_confidence(verification_result['confidence']),
                        'confidence': verification_result['confidence'],
                        'message': f'Face verification failed: {verification_result["match_percentage"]:.1f}% match'
                    })

            elif face_count == 0:
                analysis['incidents'].append({
                    'type': 'no_face',
                    'severity': 'medium',
                    'confidence': 0.0,
                    'message': 'No face detected in frame'
                })

            elif face_count > 1:
                severity = 'critical' if face_count > 2 else 'high'
                analysis['incidents'].append({
                    'type': 'multiple_faces',
                    'severity': severity,
                    'confidence': 1.0,
                    'message': f'Multiple faces detected: {face_count}'
                })

            # Additional analysis
            if faces:
                # Check for face obscuration (simplified)
                obscuration_result = self._check_face_obscuration(image_data, faces)
                if obscuration_result['obscured']:
                    analysis['incidents'].append({
                        'type': 'face_obscured',
                        'severity': 'medium',
                        'confidence': obscuration_result['confidence'],
                        'message': 'Face appears to be obscured'
                    })

            analysis['face_analysis'] = face_analysis
            analysis['total_incidents'] = len(analysis['incidents'])

            return analysis

        except Exception as e:
            logger.error(f"Frame analysis failed: {e}")
            return {
                'timestamp': datetime.utcnow().isoformat(),
                'error': str(e),
                'face_analysis': {},
                'incidents': []
            }

    def _calculate_severity_from_confidence(self, confidence: float) -> str:
        """Calculate incident severity based on confidence score"""
        if confidence >= 0.4:
            return 'low'
        elif confidence >= 0.3:
            return 'medium'
        elif confidence >= 0.2:
            return 'high'
        else:
            return 'critical'

    def _check_face_obscuration(self, image_data: bytes, faces: List[Dict]) -> Dict[str, Any]:
        """Check if face is obscured (basic implementation)"""
        try:
            # This is a simplified check - in production, use more sophisticated methods
            nparr = np.frombuffer(image_data, np.uint8)
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            if image is None or not faces:
                return {'obscured': False, 'confidence': 0.0}

            # Get the primary face (largest one)
            primary_face = max(faces, key=lambda f: f['width'] * f['height'])
            x, y, w, h = primary_face['x'], primary_face['y'], primary_face['width'], primary_face['height']

            # Extract face region
            face_region = image[y:y+h, x:x+w]

            # Convert to grayscale
            gray_face = cv2.cvtColor(face_region, cv2.COLOR_BGR2GRAY)

            # Calculate edge density (low edge density might indicate obscuration)
            edges = cv2.Canny(gray_face, 50, 150)
            edge_density = np.sum(edges > 0) / (w * h)

            # Simple threshold for obscuration detection
            obscured = edge_density < 0.02  # Adjust threshold as needed
            confidence = max(0.0, min(1.0, 1.0 - (edge_density * 20)))  # Normalize to 0-1

            return {
                'obscured': obscured,
                'confidence': confidence,
                'edge_density': edge_density
            }

        except Exception as e:
            logger.error(f"Face obscuration check failed: {e}")
            return {'obscured': False, 'confidence': 0.0}

    def get_face_recognition_stats(self) -> Dict[str, Any]:
        """Get face recognition system statistics"""
        return {
            'recognition_threshold': self.recognition_threshold,
            'frame_processing_size': self.frame_processing_size,
            'min_face_size': self.min_face_size,
            'face_recognition_model': self.face_recognition_model,
            'cascade_classifiers': {
                'frontal': self.face_cascade.empty() == False,
                'profile': self.profile_cascade.empty() == False
            }
        }

    def update_configuration(self, config: Dict[str, Any]) -> bool:
        """Update face recognition configuration"""
        try:
            if 'recognition_threshold' in config:
                new_threshold = float(config['recognition_threshold'])
                if 0.0 <= new_threshold <= 1.0:
                    self.recognition_threshold = new_threshold
                    logger.info(f"Updated recognition threshold to {new_threshold}")

            if 'frame_processing_size' in config:
                new_size = config['frame_processing_size']
                if isinstance(new_size, (tuple, list)) and len(new_size) == 2:
                    self.frame_processing_size = tuple(new_size)
                    logger.info(f"Updated frame processing size to {new_size}")

            if 'min_face_size' in config:
                new_size = config['min_face_size']
                if isinstance(new_size, (tuple, list)) and len(new_size) == 2:
                    self.min_face_size = tuple(new_size)
                    logger.info(f"Updated minimum face size to {new_size}")

            return True

        except Exception as e:
            logger.error(f"Failed to update face recognition configuration: {e}")
            return False