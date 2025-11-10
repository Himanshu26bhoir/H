// E-Proctoring System - Registration JavaScript

let currentStep = 1;
let capturedPhotos = [];
let stream = null;
let faceDetectionInterval = null;

// API Base URL
const API_BASE_URL = '/api';

// Initialize on page load
document.addEventListener('DOMContentLoaded', function() {
    // Setup form validation
    setupFormValidation();

    // Setup password strength checker
    setupPasswordStrengthChecker();

    // Check if user is already logged in
    checkAuthStatus();
});

function setupFormValidation() {
    const form = document.getElementById('registration-form');
    const inputs = form.querySelectorAll('input[required]');

    inputs.forEach(input => {
        input.addEventListener('blur', () => validateField(input));
        input.addEventListener('input', () => {
            if (input.classList.contains('border-red-500')) {
                validateField(input);
            }
        });
    });
}

function setupPasswordStrengthChecker() {
    const passwordInput = document.getElementById('password');
    const strengthIndicator = document.getElementById('password-strength');

    passwordInput.addEventListener('input', function() {
        const strength = checkPasswordStrength(this.value);
        updatePasswordStrengthIndicator(strength, strengthIndicator);
    });
}

function checkPasswordStrength(password) {
    let strength = 0;

    // Length check
    if (password.length >= 8) strength++;
    if (password.length >= 12) strength++;

    // Character variety checks
    if (/[a-z]/.test(password)) strength++;
    if (/[A-Z]/.test(password)) strength++;
    if (/[0-9]/.test(password)) strength++;
    if (/[^A-Za-z0-9]/.test(password)) strength++;

    return Math.min(strength, 5);
}

function updatePasswordStrengthIndicator(strength, indicator) {
    const messages = [
        { text: 'Very Weak', color: 'text-red-600' },
        { text: 'Weak', color: 'text-red-500' },
        { text: 'Fair', color: 'text-yellow-600' },
        { text: 'Good', color: 'text-blue-600' },
        { text: 'Strong', color: 'text-green-600' },
        { text: 'Very Strong', color: 'text-green-500' }
    ];

    const message = messages[strength];
    indicator.innerHTML = `<span class="${message.color}">Password strength: ${message.text}</span>`;
}

function validateField(field) {
    const value = field.value.trim();
    let isValid = true;
    let errorMessage = '';

    // Remove previous error styling
    field.classList.remove('border-red-500', 'border-green-500');

    // Specific validations
    switch(field.id) {
        case 'name':
            if (value.length < 2) {
                isValid = false;
                errorMessage = 'Name must be at least 2 characters';
            } else if (value.length > 100) {
                isValid = false;
                errorMessage = 'Name must be less than 100 characters';
            }
            break;

        case 'email':
            const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            if (!emailRegex.test(value)) {
                isValid = false;
                errorMessage = 'Please enter a valid email address';
            }
            break;

        case 'student_id':
            if (value.length < 3) {
                isValid = false;
                errorMessage = 'Student ID must be at least 3 characters';
            } else if (!/^[a-zA-Z0-9\-_]+$/.test(value)) {
                isValid = false;
                errorMessage = 'Student ID can only contain letters, numbers, hyphens, and underscores';
            }
            break;

        case 'password':
            if (value.length < 8) {
                isValid = false;
                errorMessage = 'Password must be at least 8 characters';
            }
            break;
    }

    if (!isValid) {
        field.classList.add('border-red-500');
        showFieldError(field, errorMessage);
    } else {
        field.classList.add('border-green-500');
        hideFieldError(field);
    }

    return isValid;
}

function showFieldError(field, message) {
    // Remove existing error
    hideFieldError(field);

    // Create error element
    const error = document.createElement('div');
    error.className = 'text-red-500 text-xs mt-1 field-error';
    error.textContent = message;

    // Insert after field
    field.parentNode.insertBefore(error, field.nextSibling);
}

function hideFieldError(field) {
    const error = field.parentNode.querySelector('.field-error');
    if (error) {
        error.remove();
    }
}

function validateStep1() {
    const form = document.getElementById('registration-form');
    const requiredFields = form.querySelectorAll('input[required]');
    let isValid = true;

    requiredFields.forEach(field => {
        if (!validateField(field)) {
            isValid = false;
        }
    });

    if (!isValid) {
        showAlert('Please fill in all required fields correctly.', 'error');
        return false;
    }

    return true;
}

function nextStep(step) {
    if (step === 1 && !validateStep1()) {
        return;
    }

    if (step === 2 && capturedPhotos.length < 3) {
        showAlert('Please capture at least 3 photos before proceeding.', 'error');
        return;
    }

    // Hide current step content
    document.getElementById(`step${step}-content`).classList.add('hidden');
    document.getElementById(`step${step}`).classList.remove('active');
    document.getElementById(`step${step}`).classList.add('completed');

    // Show next step content
    currentStep = step + 1;
    document.getElementById(`step${currentStep}-content`).classList.remove('hidden');
    document.getElementById(`step${currentStep}`).classList.add('active');

    // Special handling for step 3 (confirmation)
    if (currentStep === 3) {
        populateConfirmation();
    }
}

function previousStep(step) {
    // Hide current step content
    document.getElementById(`step${step}-content`).classList.add('hidden');
    document.getElementById(`step${step}`).classList.remove('active');

    // Show previous step content
    currentStep = step - 1;
    document.getElementById(`step${currentStep}-content`).classList.remove('hidden');
    document.getElementById(`step${currentStep}`).classList.add('active');
}

function populateConfirmation() {
    const form = document.getElementById('registration-form');

    document.getElementById('confirm-name').textContent = form.name.value;
    document.getElementById('confirm-student-id').textContent = form.student_id.value;
    document.getElementById('confirm-email').textContent = form.email.value;
    document.getElementById('confirm-photos').textContent = `${capturedPhotos.length} photos captured`;

    // Setup terms checkbox listener
    const termsCheckbox = document.getElementById('terms-checkbox');
    const submitButton = document.getElementById('submit-button');

    termsCheckbox.addEventListener('change', function() {
        submitButton.disabled = !this.checked;
    });
}

// Camera and Photo Functions
async function startCamera() {
    try {
        const video = document.getElementById('webcam-video');
        const startButton = document.getElementById('start-camera');
        const captureButton = document.getElementById('capture-photo');
        const indicator = document.getElementById('capture-indicator');
        const status = document.getElementById('capture-status');

        // Update UI
        startButton.disabled = true;
        indicator.classList.remove('hidden');
        status.textContent = 'Requesting camera access...';

        // Get user media
        stream = await navigator.mediaDevices.getUserMedia({
            video: {
                width: { ideal: 640 },
                height: { ideal: 480 },
                facingMode: 'user'
            }
        });

        video.srcObject = stream;

        // Wait for video to be ready
        video.onloadedmetadata = () => {
            status.textContent = 'Camera ready';
            captureButton.disabled = false;
            startButton.innerHTML = '<i class="fas fa-stop mr-2"></i>Stop Camera';
            startButton.onclick = stopCamera;

            // Start face detection
            startFaceDetection();
        };

    } catch (error) {
        console.error('Error accessing camera:', error);
        showAlert('Failed to access camera. Please ensure you have granted camera permissions.', 'error');

        // Reset UI
        const startButton = document.getElementById('start-camera');
        startButton.disabled = false;
        document.getElementById('capture-indicator').classList.add('hidden');
    }
}

function stopCamera() {
    if (stream) {
        stream.getTracks().forEach(track => track.stop());
        stream = null;
    }

    const video = document.getElementById('webcam-video');
    video.srcObject = null;

    // Stop face detection
    if (faceDetectionInterval) {
        clearInterval(faceDetectionInterval);
        faceDetectionInterval = null;
    }

    // Update UI
    const startButton = document.getElementById('start-camera');
    const captureButton = document.getElementById('capture-photo');
    const indicator = document.getElementById('capture-indicator');

    startButton.innerHTML = '<i class="fas fa-video mr-2"></i>Start Camera';
    startButton.onclick = startCamera;
    startButton.disabled = false;
    captureButton.disabled = true;
    indicator.classList.add('hidden');

    // Clear face overlay
    const canvas = document.getElementById('face-canvas');
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
}

function startFaceDetection() {
    const video = document.getElementById('webcam-video');
    const canvas = document.getElementById('face-canvas');
    const ctx = canvas.getContext('2d');
    const status = document.getElementById('capture-status');

    // Set canvas size to match video
    video.addEventListener('loadedmetadata', () => {
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
    });

    // Simple face detection simulation
    faceDetectionInterval = setInterval(() => {
        if (!video.videoWidth || !video.videoHeight) return;

        ctx.clearRect(0, 0, canvas.width, canvas.height);

        // Simulate face detection with a box in the center
        // In a real implementation, this would use actual face detection
        const boxWidth = canvas.width * 0.3;
        const boxHeight = canvas.height * 0.4;
        const boxX = (canvas.width - boxWidth) / 2;
        const boxY = (canvas.height - boxHeight) / 2;

        ctx.strokeStyle = '#10b981';
        ctx.lineWidth = 2;
        ctx.strokeRect(boxX, boxY, boxWidth, boxHeight);

        // Add corner indicators
        const cornerLength = 20;
        ctx.beginPath();
        // Top-left
        ctx.moveTo(boxX, boxY + cornerLength);
        ctx.lineTo(boxX, boxY);
        ctx.lineTo(boxX + cornerLength, boxY);
        // Top-right
        ctx.moveTo(boxX + boxWidth - cornerLength, boxY);
        ctx.lineTo(boxX + boxWidth, boxY);
        ctx.lineTo(boxX + boxWidth, boxY + cornerLength);
        // Bottom-left
        ctx.moveTo(boxX, boxY + boxHeight - cornerLength);
        ctx.lineTo(boxX, boxY + boxHeight);
        ctx.lineTo(boxX + cornerLength, boxY + boxHeight);
        // Bottom-right
        ctx.moveTo(boxX + boxWidth - cornerLength, boxY + boxHeight);
        ctx.lineTo(boxX + boxWidth, boxY + boxHeight);
        ctx.lineTo(boxX + boxWidth, boxY + boxHeight - cornerLength);
        ctx.stroke();

        status.textContent = 'Position face in frame';
        status.className = 'text-green-400';

    }, 100);
}

function capturePhoto() {
    const video = document.getElementById('webcam-video');
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d');

    // Set canvas size to match video
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    // Draw current video frame to canvas
    context.drawImage(video, 0, 0, canvas.width, canvas.height);

    // Convert to base64
    const imageData = canvas.toDataURL('image/jpeg');

    // Add photo to gallery
    addPhotoToGallery(imageData);

    // Update UI
    const captureButton = document.getElementById('capture-photo');
    const retakeButton = document.getElementById('retake-photo');

    captureButton.disabled = true;
    retakeButton.classList.remove('hidden');

    // Check if we have enough photos
    if (capturedPhotos.length >= 3) {
        document.getElementById('proceed-to-confirmation').disabled = false;
        showAlert(`Photo captured! ${capturedPhotos.length}/3 photos collected.`, 'success');
    } else {
        showAlert(`Photo captured! ${capturedPhotos.length}/3 photos collected.`, 'success');
    }
}

function addPhotoToGallery(imageData) {
    capturedPhotos.push(imageData);

    const gallery = document.getElementById('photo-gallery');
    const photoItem = document.createElement('div');
    photoItem.className = 'photo-item';
    photoItem.innerHTML = `
        <img src="${imageData}" alt="Captured face ${capturedPhotos.length}">
        <div class="photo-status status-good">
            <i class="fas fa-check"></i> ${capturedPhotos.length}
        </div>
    `;

    gallery.appendChild(photoItem);
}

function retakePhoto() {
    if (capturedPhotos.length > 0) {
        capturedPhotos.pop();

        // Remove last photo from gallery
        const gallery = document.getElementById('photo-gallery');
        if (gallery.lastChild) {
            gallery.removeChild(gallery.lastChild);
        }

        // Update UI
        const captureButton = document.getElementById('capture-photo');
        const retakeButton = document.getElementById('retake-photo');

        captureButton.disabled = false;
        retakeButton.classList.add('hidden');

        // Disable proceed button if not enough photos
        if (capturedPhotos.length < 3) {
            document.getElementById('proceed-to-confirmation').disabled = true;
        }

        showAlert('Photo removed. Please capture another one.', 'warning');
    }
}

async function submitRegistration() {
    const form = document.getElementById('registration-form');
    const loadingOverlay = document.getElementById('loading-overlay');

    // Show loading overlay
    loadingOverlay.classList.remove('hidden');

    try {
        // Prepare registration data
        const registrationData = {
            name: form.name.value.trim(),
            email: form.email.value.trim().toLowerCase(),
            password: form.password.value,
            student_id: form.student_id.value.trim(),
            face_images: capturedPhotos
        };

        // Send registration request
        const response = await fetch(`${API_BASE_URL}/auth/register`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(registrationData)
        });

        const result = await response.json();

        if (response.ok) {
            // Registration successful
            showAlert('Registration successful! Redirecting to login...', 'success');

            // Store token
            if (result.token) {
                localStorage.setItem('auth_token', result.token);
                localStorage.setItem('user_data', JSON.stringify(result.user));
            }

            // Redirect after a short delay
            setTimeout(() => {
                window.location.href = 'exam.html';
            }, 2000);

        } else {
            // Registration failed
            throw new Error(result.error || 'Registration failed');
        }

    } catch (error) {
        console.error('Registration error:', error);
        showAlert(error.message || 'Registration failed. Please try again.', 'error');
        loadingOverlay.classList.add('hidden');
    }
}

// Alert functions
function showAlert(message, type = 'info') {
    const alertContainer = document.getElementById('alert-container');

    const alert = document.createElement('div');
    alert.className = `${type}-message`;
    alert.innerHTML = `
        <div class="flex items-center">
            <i class="fas ${getAlertIcon(type)} mr-2"></i>
            <span>${message}</span>
            <button onclick="this.parentElement.parentElement.remove()" class="ml-auto">
                <i class="fas fa-times"></i>
            </button>
        </div>
    `;

    alertContainer.appendChild(alert);

    // Auto-remove after 5 seconds
    setTimeout(() => {
        if (alert.parentElement) {
            alert.remove();
        }
    }, 5000);
}

function getAlertIcon(type) {
    const icons = {
        'success': 'fa-check-circle',
        'error': 'fa-exclamation-circle',
        'warning': 'fa-exclamation-triangle',
        'info': 'fa-info-circle'
    };
    return icons[type] || 'fa-info-circle';
}

// Auth status check
function checkAuthStatus() {
    const token = localStorage.getItem('auth_token');
    if (token) {
        // User is already logged in, redirect to exam page
        window.location.href = 'exam.html';
    }
}

// Cleanup on page unload
window.addEventListener('beforeunload', () => {
    stopCamera();
});