"""Authentication routes for user registration, login, and token management"""

import os
import base64
import io
from datetime import datetime
from flask import Blueprint, request, jsonify, current_app
from werkzeug.datastructures import FileStorage

from backend.app import db
from backend.models.user import User
from backend.services.face_recognition import FaceRecognitionService
from backend.services.storage_service import StorageService
from backend.utils.security import SecurityUtils, require_jwt
from backend.utils.validators import InputValidator, ValidationError

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/register', methods=['POST'])
def register():
    """Register a new user with face data enrollment"""
    try:
        # Validate input data
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400

        validated_data = InputValidator.validate_user_registration(data)

        # Check if user already exists
        if User.find_by_email(validated_data['email']):
            return jsonify({'error': 'Email already exists'}), 409

        if User.find_by_student_id(validated_data['student_id']):
            return jsonify({'error': 'Student ID already exists'}), 409

        # Process face images and extract encodings
        face_images = validated_data['face_images']
        face_encodings = []
        face_image_path = None

        try:
            # Initialize face recognition service
            face_service = FaceRecognitionService()

            # Process each face image
            for i, image_data in enumerate(face_images):
                # Decode base64 image
                image_bytes = base64.b64decode(image_data.split(',')[1])

                # Extract face encoding
                encoding = face_service.extract_face_encoding(image_bytes)
                if encoding is None:
                    return jsonify({
                        'error': f'No face detected in image {i+1}',
                        'message': 'Please ensure your face is clearly visible in all photos'
                    }), 400

                face_encodings.append(encoding)

            # Save the first face image as profile picture
            if face_images:
                profile_image_data = base64.b64decode(face_images[0].split(',')[1])
                storage_service = StorageService()
                face_image_path = storage_service.save_profile_image(
                    validated_data['student_id'],
                    profile_image_data
                )

        except Exception as e:
            current_app.logger.error(f"Face processing failed: {e}")
            return jsonify({'error': 'Face processing failed. Please try again.'}), 500

        # Create new user
        user = User(
            name=validated_data['name'],
            email=validated_data['email'],
            student_id=validated_data['student_id'],
            face_encodings=face_encodings,
            face_image_path=face_image_path,
            is_active=True,
            email_verified=False
        )
        user.set_password(validated_data['password'])

        db.session.add(user)
        db.session.commit()

        # Generate JWT token
        token = SecurityUtils.generate_jwt_token(
            user.id,
            user.email,
            user.is_admin
        )

        # Log security event
        SecurityUtils.log_security_event(
            'user_registration',
            f'New user registered: {user.email}',
            user.id
        )

        return jsonify({
            'message': 'User registered successfully',
            'user': user.to_dict(),
            'token': token
        }), 201

    except ValidationError as e:
        return jsonify({
            'error': 'Validation failed',
            'details': e.field if isinstance(e.field, dict) else str(e)
        }), 400
    except Exception as e:
        current_app.logger.error(f"Registration failed: {e}")
        db.session.rollback()
        return jsonify({'error': 'Registration failed'}), 500

@auth_bp.route('/login', methods=['POST'])
def login():
    """Authenticate user and return JWT token"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400

        validated_data = InputValidator.validate_login_data(data)

        # Find user by email
        user = User.find_by_email(validated_data['email'])
        if not user:
            return jsonify({'error': 'Invalid email or password'}), 401

        # Check if user is active
        if not user.is_active:
            return jsonify({'error': 'Account is deactivated'}), 401

        # Verify password
        if not user.check_password(validated_data['password']):
            # Log failed login attempt
            SecurityUtils.log_security_event(
                'login_failed',
                f'Failed login attempt for: {user.email}',
                user.id
            )
            return jsonify({'error': 'Invalid email or password'}), 401

        # Update last login
        user.update_last_login()

        # Generate JWT token
        token = SecurityUtils.generate_jwt_token(
            user.id,
            user.email,
            user.is_admin
        )

        # Generate refresh token
        refresh_token = SecurityUtils.generate_refresh_token(user.id)

        # Log successful login
        SecurityUtils.log_security_event(
            'login_success',
            f'User logged in: {user.email}',
            user.id
        )

        return jsonify({
            'message': 'Login successful',
            'user': user.to_dict(),
            'token': token,
            'refresh_token': refresh_token
        }), 200

    except ValidationError as e:
        return jsonify({
            'error': 'Validation failed',
            'details': e.field if isinstance(e.field, dict) else str(e)
        }), 400
    except Exception as e:
        current_app.logger.error(f"Login failed: {e}")
        return jsonify({'error': 'Login failed'}), 500

@auth_bp.route('/refresh', methods=['POST'])
def refresh_token():
    """Refresh JWT token using refresh token"""
    try:
        data = request.get_json()
        if not data or not data.get('refresh_token'):
            return jsonify({'error': 'Refresh token required'}), 400

        # Verify refresh token
        payload = SecurityUtils.verify_jwt_token(data['refresh_token'])
        if not payload or payload.get('type') != 'refresh':
            return jsonify({'error': 'Invalid refresh token'}), 401

        # Find user
        user = User.query.get(payload.get('user_id'))
        if not user or not user.is_active:
            return jsonify({'error': 'User not found or inactive'}), 401

        # Generate new access token
        new_token = SecurityUtils.generate_jwt_token(
            user.id,
            user.email,
            user.is_admin
        )

        return jsonify({
            'token': new_token
        }), 200

    except Exception as e:
        current_app.logger.error(f"Token refresh failed: {e}")
        return jsonify({'error': 'Token refresh failed'}), 500

@auth_bp.route('/logout', methods=['POST'])
@require_jwt
def logout():
    """Logout user (client-side token removal)"""
    try:
        # Log logout event
        SecurityUtils.log_security_event(
            'user_logout',
            f'User logged out: {request.current_user_email}',
            request.current_user_id
        )

        return jsonify({'message': 'Logout successful'}), 200

    except Exception as e:
        current_app.logger.error(f"Logout failed: {e}")
        return jsonify({'error': 'Logout failed'}), 500

@auth_bp.route('/verify', methods=['POST'])
@require_jwt
def verify_token():
    """Verify if JWT token is valid"""
    try:
        user = User.query.get(request.current_user_id)
        if not user or not user.is_active:
            return jsonify({'error': 'User not found or inactive'}), 401

        return jsonify({
            'valid': True,
            'user': user.to_dict()
        }), 200

    except Exception as e:
        current_app.logger.error(f"Token verification failed: {e}")
        return jsonify({'error': 'Token verification failed'}), 500

@auth_bp.route('/change-password', methods=['POST'])
@require_jwt
def change_password():
    """Change user password"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400

        # Validate required fields
        required_fields = ['current_password', 'new_password']
        for field in required_fields:
            if not data.get(field):
                return jsonify({'error': f'{field} is required'}), 400

        # Validate new password strength
        is_strong, message = SecurityUtils.validate_password_strength(data['new_password'])
        if not is_strong:
            return jsonify({'error': message}), 400

        # Get user
        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Verify current password
        if not user.check_password(data['current_password']):
            return jsonify({'error': 'Current password is incorrect'}), 401

        # Update password
        user.set_password(data['new_password'])
        db.session.commit()

        # Log password change
        SecurityUtils.log_security_event(
            'password_changed',
            f'Password changed for user: {user.email}',
            user.id
        )

        return jsonify({'message': 'Password changed successfully'}), 200

    except Exception as e:
        current_app.logger.error(f"Password change failed: {e}")
        db.session.rollback()
        return jsonify({'error': 'Password change failed'}), 500

@auth_bp.route('/face-enrollment', methods=['POST'])
@require_jwt
def face_enrollment():
    """Add or update face recognition data"""
    try:
        data = request.get_json()
        if not data or not data.get('face_images'):
            return jsonify({'error': 'Face images are required'}), 400

        face_images = data['face_images']
        if len(face_images) < 3:
            return jsonify({'error': 'At least 3 face images are required'}), 400

        # Get user
        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Process face images
        face_encodings = []
        try:
            face_service = FaceRecognitionService()

            for i, image_data in enumerate(face_images):
                if not InputValidator.validate_base64_image(image_data):
                    return jsonify({'error': f'Invalid face image format at index {i+1}'}), 400

                image_bytes = base64.b64decode(image_data.split(',')[1])
                encoding = face_service.extract_face_encoding(image_bytes)
                if encoding is None:
                    return jsonify({'error': f'No face detected in image {i+1}'}), 400

                face_encodings.append(encoding)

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
            current_app.logger.error(f"Face enrollment failed: {e}")
            return jsonify({'error': 'Face processing failed'}), 500

        # Update user face data
        user.clear_face_encodings()
        for encoding in face_encodings:
            user.add_face_encoding(encoding)

        db.session.commit()

        # Log face enrollment
        SecurityUtils.log_security_event(
            'face_enrollment',
            f'Face data updated for user: {user.email}',
            user.id
        )

        return jsonify({
            'message': 'Face enrollment successful',
            'face_encodings_count': len(face_encodings)
        }), 200

    except Exception as e:
        current_app.logger.error(f"Face enrollment failed: {e}")
        db.session.rollback()
        return jsonify({'error': 'Face enrollment failed'}), 500

@auth_bp.route('/me', methods=['GET'])
@require_jwt
def get_current_user():
    """Get current user profile"""
    try:
        user = User.query.get(request.current_user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        return jsonify({
            'user': user.to_dict()
        }), 200

    except Exception as e:
        current_app.logger.error(f"Get current user failed: {e}")
        return jsonify({'error': 'Failed to get user data'}), 500