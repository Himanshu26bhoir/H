"""Storage service for handling file uploads and evidence management"""

import os
import uuid
import hashlib
import shutil
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from pathlib import Path

from flask import current_app

class StorageService:
    """Service for managing file storage and evidence handling"""

    def __init__(self):
        """Initialize storage service"""
        self.upload_folder = Path(current_app.config.get('UPLOAD_FOLDER', './uploads'))
        self.evidence_folder = self.upload_folder / 'evidence'
        self.profiles_folder = self.upload_folder / 'profiles'
        self.temp_folder = self.upload_folder / 'temp'

        # Create directories if they don't exist
        self._ensure_directories()

        # Retention settings
        self.evidence_retention_days = current_app.config.get('EVIDENCE_RETENTION_DAYS', 90)

    def _ensure_directories(self):
        """Ensure all required directories exist"""
        for folder in [self.upload_folder, self.evidence_folder, self.profiles_folder, self.temp_folder]:
            folder.mkdir(parents=True, exist_ok=True)

    def _generate_file_path(self, folder: Path, filename: str, prefix: str = '') -> str:
        """Generate unique file path"""
        # Create subdirectories by date for organization
        date_path = datetime.now().strftime('%Y/%m/%d')
        target_folder = folder / date_path
        target_folder.mkdir(parents=True, exist_ok=True)

        # Generate unique filename
        if prefix:
            filename = f"{prefix}_{filename}"

        # Add UUID to ensure uniqueness
        name, ext = os.path.splitext(filename)
        unique_filename = f"{name}_{uuid.uuid4().hex[:8]}{ext}"

        return str(target_folder / unique_filename)

    def _calculate_file_hash(self, file_data: bytes) -> str:
        """Calculate SHA-256 hash of file data"""
        return hashlib.sha256(file_data).hexdigest()

    def save_profile_image(self, student_id: str, image_data: bytes, file_extension: str = '.jpg') -> Optional[str]:
        """Save student profile image"""
        try:
            # Validate file data
            if not image_data:
                raise ValueError("No image data provided")

            # Generate filename
            filename = f"{student_id}_profile{file_extension}"
            file_path = self._generate_file_path(self.profiles_folder, filename, 'profile')

            # Save file
            with open(file_path, 'wb') as f:
                f.write(image_data)

            # Calculate and store hash for integrity
            file_hash = self._calculate_file_hash(image_data)

            # Return relative path from upload folder
            relative_path = os.path.relpath(file_path, self.upload_folder)
            current_app.logger.info(f"Profile image saved: {relative_path} (hash: {file_hash[:16]}...)")

            return relative_path

        except Exception as e:
            current_app.logger.error(f"Failed to save profile image: {e}")
            return None

    def save_evidence_image(self, session_id: str, incident_id: str, image_data: bytes,
                           frame_metadata: Optional[Dict] = None) -> Optional[str]:
        """Save evidence image for incident"""
        try:
            # Validate file data
            if not image_data:
                raise ValueError("No image data provided")

            # Generate filename with incident context
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{session_id}_{incident_id}_{timestamp}.jpg"
            file_path = self._generate_file_path(self.evidence_folder, filename, 'evidence')

            # Save image
            with open(file_path, 'wb') as f:
                f.write(image_data)

            # Save metadata file if provided
            if frame_metadata:
                metadata_path = file_path.replace('.jpg', '_metadata.json')
                import json
                with open(metadata_path, 'w') as f:
                    json.dump({
                        'session_id': session_id,
                        'incident_id': incident_id,
                        'timestamp': timestamp,
                        'file_hash': self._calculate_file_hash(image_data),
                        'frame_metadata': frame_metadata
                    }, f, indent=2)

            # Return relative path
            relative_path = os.path.relpath(file_path, self.upload_folder)
            current_app.logger.info(f"Evidence image saved: {relative_path}")

            return relative_path

        except Exception as e:
            current_app.logger.error(f"Failed to save evidence image: {e}")
            return None

    def save_temp_file(self, file_data: bytes, file_extension: str = '.tmp') -> Optional[str]:
        """Save temporary file"""
        try:
            if not file_data:
                return None

            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"temp_{timestamp}_{uuid.uuid4().hex[:8]}{file_extension}"
            file_path = self._generate_file_path(self.temp_folder, filename, 'temp')

            with open(file_path, 'wb') as f:
                f.write(file_data)

            return file_path

        except Exception as e:
            current_app.logger.error(f"Failed to save temp file: {e}")
            return None

    def get_file_path(self, relative_path: str) -> Optional[str]:
        """Get absolute file path from relative path"""
        try:
            file_path = self.upload_folder / relative_path
            if file_path.exists():
                return str(file_path)
            return None
        except Exception as e:
            current_app.logger.error(f"Failed to get file path: {e}")
            return None

    def read_file(self, relative_path: str) -> Optional[bytes]:
        """Read file data from storage"""
        try:
            file_path = self.get_file_path(relative_path)
            if file_path:
                with open(file_path, 'rb') as f:
                    return f.read()
            return None
        except Exception as e:
            current_app.logger.error(f"Failed to read file {relative_path}: {e}")
            return None

    def delete_file(self, relative_path: str) -> bool:
        """Delete file from storage"""
        try:
            file_path = self.get_file_path(relative_path)
            if file_path and os.path.exists(file_path):
                os.remove(file_path)
                current_app.logger.info(f"File deleted: {relative_path}")
                return True
            return False
        except Exception as e:
            current_app.logger.error(f"Failed to delete file {relative_path}: {e}")
            return False

    def cleanup_temp_files(self, max_age_hours: int = 24) -> int:
        """Clean up old temporary files"""
        try:
            cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
            deleted_count = 0

            for file_path in self.temp_folder.rglob('*'):
                if file_path.is_file():
                    file_time = datetime.fromtimestamp(file_path.stat().st_mtime)
                    if file_time < cutoff_time:
                        file_path.unlink()
                        deleted_count += 1

            current_app.logger.info(f"Cleaned up {deleted_count} temporary files")
            return deleted_count

        except Exception as e:
            current_app.logger.error(f"Failed to cleanup temp files: {e}")
            return 0

    def cleanup_old_evidence(self) -> int:
        """Clean up old evidence files based on retention policy"""
        try:
            cutoff_date = datetime.now() - timedelta(days=self.evidence_retention_days)
            deleted_count = 0

            for file_path in self.evidence_folder.rglob('*'):
                if file_path.is_file():
                    file_time = datetime.fromtimestamp(file_path.stat().st_mtime)
                    if file_time < cutoff_date:
                        file_path.unlink()
                        deleted_count += 1

            current_app.logger.info(f"Cleaned up {deleted_count} old evidence files")
            return deleted_count

        except Exception as e:
            current_app.logger.error(f"Failed to cleanup old evidence: {e}")
            return 0

    def get_storage_stats(self) -> Dict[str, Any]:
        """Get storage usage statistics"""
        try:
            stats = {
                'upload_folder': str(self.upload_folder),
                'total_size_bytes': 0,
                'file_count': 0,
                'folders': {}
            }

            # Calculate stats for each folder
            for folder_name, folder_path in [
                ('evidence', self.evidence_folder),
                ('profiles', self.profiles_folder),
                ('temp', self.temp_folder)
            ]:
                folder_stats = self._calculate_folder_stats(folder_path)
                stats['folders'][folder_name] = folder_stats
                stats['total_size_bytes'] += folder_stats['size_bytes']
                stats['file_count'] += folder_stats['file_count']

            # Convert to human readable format
            stats['total_size_mb'] = round(stats['total_size_bytes'] / (1024 * 1024), 2)

            return stats

        except Exception as e:
            current_app.logger.error(f"Failed to get storage stats: {e}")
            return {}

    def _calculate_folder_stats(self, folder_path: Path) -> Dict[str, Any]:
        """Calculate statistics for a specific folder"""
        try:
            size_bytes = 0
            file_count = 0

            if folder_path.exists():
                for file_path in folder_path.rglob('*'):
                    if file_path.is_file():
                        size_bytes += file_path.stat().st_size
                        file_count += 1

            return {
                'path': str(folder_path),
                'size_bytes': size_bytes,
                'size_mb': round(size_bytes / (1024 * 1024), 2),
                'file_count': file_count
            }

        except Exception as e:
            current_app.logger.error(f"Failed to calculate folder stats for {folder_path}: {e}")
            return {
                'path': str(folder_path),
                'size_bytes': 0,
                'size_mb': 0,
                'file_count': 0
            }

    def validate_image_file(self, file_data: bytes, max_size_mb: int = 16) -> Dict[str, Any]:
        """Validate image file data"""
        try:
            # Check file size
            file_size_mb = len(file_data) / (1024 * 1024)
            if file_size_mb > max_size_mb:
                return {
                    'valid': False,
                    'error': f'File size ({file_size_mb:.2f}MB) exceeds maximum ({max_size_mb}MB)'
                }

            # Check if it's a valid image by trying to decode with PIL
            try:
                from PIL import Image
                import io
                image = Image.open(io.BytesIO(file_data))
                image.verify()  # Verify it's a valid image

                # Get image info
                image = Image.open(io.BytesIO(file_data))  # Reopen after verify
                width, height = image.size
                format_name = image.format

                return {
                    'valid': True,
                    'width': width,
                    'height': height,
                    'format': format_name,
                    'size_mb': file_size_mb
                }

            except Exception as e:
                return {
                    'valid': False,
                    'error': f'Invalid image file: {str(e)}'
                }

        except Exception as e:
            return {
                'valid': False,
                'error': f'Validation failed: {str(e)}'
            }

    def create_backup(self, backup_name: Optional[str] = None) -> Optional[str]:
        """Create a backup of the upload folder"""
        try:
            if not backup_name:
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                backup_name = f"backup_{timestamp}"

            backup_path = self.upload_folder.parent / f"{backup_name}.tar.gz"

            # Create tar.gz backup
            import tarfile
            with tarfile.open(backup_path, 'w:gz') as tar:
                tar.add(self.upload_folder, arcname=os.path.basename(self.upload_folder))

            current_app.logger.info(f"Backup created: {backup_path}")
            return str(backup_path)

        except Exception as e:
            current_app.logger.error(f"Failed to create backup: {e}")
            return None

    def restore_backup(self, backup_path: str) -> bool:
        """Restore from backup"""
        try:
            if not os.path.exists(backup_path):
                raise FileNotFoundError(f"Backup file not found: {backup_path}")

            # Remove existing upload folder
            if self.upload_folder.exists():
                shutil.rmtree(self.upload_folder)

            # Extract backup
            import tarfile
            with tarfile.open(backup_path, 'r:gz') as tar:
                tar.extract_all(self.upload_folder.parent)

            # Recreate directories
            self._ensure_directories()

            current_app.logger.info(f"Backup restored from: {backup_path}")
            return True

        except Exception as e:
            current_app.logger.error(f"Failed to restore backup: {e}")
            return False