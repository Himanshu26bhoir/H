// Exam Interface JavaScript

class ExamManager {
    constructor() {
        this.sessionData = null;
        this.websocket = null;
        this.socket = null;
        this.timer = null;
        this.remainingTime = 0;
        this.totalTime = 0;
        this.incidents = [];
        this.isMonitoring = false;
        this.heartbeatInterval = null;

        // API Base URL
        this.apiBase = '/api';

        this.init();
    }

    async init() {
        // Check authentication
        if (!this.checkAuth()) {
            window.location.href = 'login.html';
            return;
        }

        // Initialize exam session
        await this.initializeExamSession();
    }

    checkAuth() {
        const token = localStorage.getItem('auth_token');
        const userData = localStorage.getItem('user_data');

        if (!token || !userData) {
            return false;
        }

        try {
            this.user = JSON.parse(userData);
            return true;
        } catch (error) {
            return false;
        }
    }

    async initializeExamSession() {
        try {
            // Create a sample exam session
            // In a real application, this would come from an exam selection screen
            const examData = {
                exam_id: 'EXAM001',
                exam_title: 'Sample Examination',
                duration_minutes: 30
            };

            const response = await fetch(`${this.apiBase}/exams/start`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${localStorage.getItem('auth_token')}`
                },
                body: JSON.stringify(examData)
            });

            if (!response.ok) {
                throw new Error('Failed to start exam session');
            }

            const result = await response.json();
            this.sessionData = result.session;

            // Initialize UI
            this.initializeUI();

            // Start WebSocket connection
            await this.connectWebSocket();

            // Start timer
            this.startTimer();

            // Hide loading overlay
            document.getElementById('loading-overlay').classList.add('hidden');
            document.getElementById('exam-content').classList.remove('hidden');

        } catch (error) {
            console.error('Error initializing exam session:', error);
            this.showAlert('Failed to initialize exam session. Please try again.', 'error');
        }
    }

    initializeUI() {
        // Set exam details
        document.getElementById('exam-title').textContent = this.sessionData.exam_title;
        document.getElementById('exam-id').textContent = this.sessionData.exam_id;

        // Update session status
        this.updateSessionStatus();
    }

    async connectWebSocket() {
        try {
            const token = localStorage.getItem('auth_token');
            const wsUrl = `ws://${window.location.host}/ws/monitoring?token=${token}`;

            this.socket = io(wsUrl);

            // Set up WebSocket event handlers
            this.socket.on('connect', () => {
                console.log('WebSocket connected');
                this.updateConnectionStatus(true);
                this.joinMonitoringSession();
            });

            this.socket.on('disconnect', () => {
                console.log('WebSocket disconnected');
                this.updateConnectionStatus(false);
            });

            this.socket.on('verification_result', (data) => {
                this.handleVerificationResult(data);
            });

            this.socket.on('alert', (data) => {
                this.handleAlert(data);
            });

            this.socket.on('session_status', (data) => {
                this.handleSessionStatus(data);
            });

        } catch (error) {
            console.error('Error connecting WebSocket:', error);
            this.updateConnectionStatus(false);
        }
    }

    joinMonitoringSession() {
        if (!this.socket || !this.sessionData) {
            return;
        }

        this.socket.emit('join_monitoring', {
            token: localStorage.getItem('auth_token'),
            session_id: this.sessionData.session_id
        });

        // Start heartbeat
        this.startHeartbeat();
    }

    startHeartbeat() {
        this.heartbeatInterval = setInterval(() => {
            if (this.socket && this.sessionData) {
                this.socket.emit('heartbeat', {
                    session_id: this.sessionData.session_id,
                    timestamp: Date.now()
                });
            }
        }, 30000); // Every 30 seconds
    }

    startTimer() {
        if (!this.sessionData) {
            return;
        }

        this.totalTime = this.sessionData.duration_minutes * 60;
        this.remainingTime = this.totalTime;

        this.timer = setInterval(() => {
            this.remainingTime--;

            if (this.remainingTime <= 0) {
                this.completeExam();
            } else {
                this.updateTimerDisplay();
            }
        }, 1000);

        this.updateTimerDisplay();
    }

    updateTimerDisplay() {
        const minutes = Math.floor(this.remainingTime / 60);
        const seconds = this.remainingTime % 60;
        const display = `${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;

        document.getElementById('timer-display').textContent = display;

        // Update progress ring
        const progress = ((this.totalTime - this.remainingTime) / this.totalTime) * 100;
        const circumference = 2 * Math.PI * 28;
        const offset = circumference - (progress / 100) * circumference;

        const progressCircle = document.getElementById('timer-progress');
        if (progressCircle) {
            progressCircle.style.strokeDashoffset = offset;
        }

        // Add warning class for low time
        if (this.remainingTime <= 300) { // 5 minutes
            document.getElementById('timer-display').classList.add('text-red-600', 'timer-critical');
        }

        // Update session duration
        const elapsed = this.totalTime - this.remainingTime;
        const elapsedMinutes = Math.floor(elapsed / 60);
        const elapsedSeconds = elapsed % 60;
        document.getElementById('session-duration').textContent =
            `${elapsedMinutes.toString().padStart(2, '0')}:${elapsedSeconds.toString().padStart(2, '0')}`;
    }

    handleVerificationResult(data) {
        const statusElement = document.getElementById('verification-status');
        const verificationIndicator = document.getElementById('verification-indicator');

        if (data.verified) {
            statusElement.className = 'verification-status status-verified';
            statusElement.innerHTML = `<i class="fas fa-check-circle mr-1"></i><span>Verified</span>`;
            verificationIndicator.classList.remove('indicator-yellow', 'indicator-red');
            verificationIndicator.classList.add('indicator-green');

            // Update verification score
            const scoreElement = document.getElementById('verification-score');
            if (scoreElement) {
                scoreElement.textContent = `${data.match_percentage?.toFixed(1) || data.confidence}%`;
                scoreElement.className = 'text-sm font-medium text-green-600';
            }
        } else {
            statusElement.className = 'verification-status status-error';
            statusElement.innerHTML = `<i class="fas fa-exclamation-triangle mr-1"></i><span>Verification Failed</span>`;
            verificationIndicator.classList.remove('indicator-green', 'indicator-yellow');
            verificationIndicator.classList.add('indicator-red');

            // Update verification score
            const scoreElement = document.getElementById('verification-score');
            if (scoreElement) {
                scoreElement.textContent = `${data.match_percentage?.toFixed(1) || data.confidence}%`;
                scoreElement.className = 'text-sm font-medium text-red-600';
            }
        }
    }

    handleAlert(data) {
        // Add to incidents list
        this.addIncident(data);

        // Show notification
        this.showAlertNotification(data);

        // Update incident count
        this.updateIncidentCount();
    }

    handleSessionStatus(data) {
        document.getElementById('session-status').textContent = data.status;
        document.getElementById('monitoring-status').textContent = data.message;

        // Update status styling based on status
        const statusElement = document.getElementById('session-status');
        statusElement.className = 'font-medium text-' + this.getStatusColor(data.status);
    }

    getStatusColor(status) {
        const colors = {
            'active': 'green-600',
            'warning': 'yellow-600',
            'terminated': 'red-600',
            'completed': 'blue-600'
        };
        return colors[status] || 'gray-600';
    }

    addIncident(incidentData) {
        this.incidents.unshift(incidentData);

        // Limit to 10 most recent incidents
        if (this.incidents.length > 10) {
            this.incidents = this.incidents.slice(0, 10);
        }

        this.updateIncidentsList();
    }

    updateIncidentsList() {
        const incidentsList = document.getElementById('incidents-list');

        if (this.incidents.length === 0) {
            incidentsList.innerHTML = '<p class="text-gray-500 text-center py-4">No incidents detected</p>';
            return;
        }

        incidentsList.innerHTML = this.incidents.map(incident => {
            const severityClass = this.getSeverityClass(incident.severity);
            const time = new Date(incident.timestamp).toLocaleTimeString();

            return `
                <div class="border-l-4 ${severityClass} pl-4 py-2">
                    <div class="flex justify-between items-start">
                        <div>
                            <div class="font-medium text-gray-900">${this.getIncidentTitle(incident.type)}</div>
                            <div class="text-sm text-gray-600">${incident.message}</div>
                        </div>
                        <div class="text-right">
                            <div class="text-xs text-gray-500">${time}</div>
                            <div class="text-xs font-medium ${severityClass}">${incident.severity.toUpperCase()}</div>
                        </div>
                    </div>
                </div>
            `;
        }).join('');
    }

    getIncidentTitle(type) {
        const titles = {
            'no_face': 'No Face Detected',
            'multiple_faces': 'Multiple Faces',
            'face_mismatch': 'Face Mismatch',
            'face_obscured': 'Face Obscured',
            'looking_away': 'Looking Away',
            'connection_lost': 'Connection Lost'
        };
        return titles[type] || 'Unknown Incident';
    }

    getSeverityClass(severity) {
        const classes = {
            'low': 'border-yellow-500',
            'medium': 'border-orange-500',
            'high': 'border-red-500',
            'critical': 'border-red-700'
        };
        return classes[severity] || 'border-gray-500';
    }

    showAlertNotification(data) {
        const alertContainer = document.getElementById('alert-container');

        const alertDiv = document.createElement('div');
        alertDiv.className = 'alert-notification';

        const severityClass = this.getAlertSeverityClass(data.severity);
        alertDiv.innerHTML = `
            <div class="bg-white rounded-lg shadow-lg p-4 border-l-4 ${severityClass}">
                <div class="flex items-start">
                    <div class="flex-shrink-0">
                        <i class="fas ${this.getAlertIcon(data.type)} text-${severityClass.replace('border-', '')} mt-1"></i>
                    </div>
                    <div class="ml-3 flex-1">
                        <h4 class="text-sm font-medium text-gray-900">
                            ${this.getIncidentTitle(data.type)}
                        </h4>
                        <p class="text-sm text-gray-600 mt-1">
                            ${data.message}
                        </p>
                        <div class="mt-2 text-xs text-gray-500">
                            ${new Date(data.timestamp).toLocaleString()}
                        </div>
                    </div>
                    <button onclick="this.parentElement.parentElement.remove()" class="ml-4 text-gray-400 hover:text-gray-600">
                        <i class="fas fa-times"></i>
                    </button>
                </div>
            </div>
        `;

        alertContainer.appendChild(alertDiv);

        // Auto-remove after 10 seconds
        setTimeout(() => {
            if (alertDiv.parentElement) {
                alertDiv.remove();
            }
        }, 10000);
    }

    getAlertSeverityClass(severity) {
        const classes = {
            'low': 'border-yellow-500',
            'medium': 'border-orange-500',
            'high': 'border-red-500',
            'critical': 'border-red-700'
        };
        return classes[severity] || 'border-gray-500';
    }

    getAlertIcon(type) {
        const icons = {
            'no_face': 'fa-user-slash',
            'multiple_faces': 'fa-users',
            'face_mismatch': 'fa-exclamation-triangle',
            'face_obscured': 'fa-eye-slash',
            'looking_away': 'fa-arrow-left',
            'connection_lost': 'fa-wifi-slash'
        };
        return icons[type] || 'fa-exclamation-circle';
    }

    updateIncidentCount() {
        const count = this.incidents.length;
        document.getElementById('incident-count').textContent = count;

        const badge = document.getElementById('incidents-badge');
        if (badge) {
            badge.textContent = count;
            badge.parentElement.classList.toggle('hidden', count === 0);
        }
    }

    updateConnectionStatus(connected) {
        const statusElement = document.getElementById('connection-status');
        const indicator = document.getElementById('websocket-indicator');

        if (connected) {
            statusElement.className = 'connection-status status-connected';
            statusElement.innerHTML = '<i class="fas fa-wifi mr-1"></i><span>Connected</span>';
            indicator.classList.remove('indicator-gray', 'indicator-red');
            indicator.classList.add('indicator-green');
        } else {
            statusElement.className = 'connection-status status-disconnected';
            statusElement.innerHTML = '<i class="fas fa-wifi-slash mr-1"></i><span>Disconnected</span>';
            indicator.classList.remove('indicator-green');
            indicator.classList.add('indicator-red');
        }
    }

    updateSessionStatus() {
        // This will be updated by WebSocket events
        document.getElementById('session-status').textContent = 'Active';
        document.getElementById('monitoring-status').textContent = 'Active';
    }

    async processFrame(frame) {
        if (!this.socket || !this.sessionData) {
            return;
        }

        try {
            this.socket.emit('video_frame', {
                session_id: this.sessionData.session_id,
                frame_data: frame,
                timestamp: Date.now()
            });

            // Update frame processing status
            const statusElement = document.getElementById('frame-processing-status');
            if (statusElement) {
                const fps = Math.round(1000 / 2000); // 0.5 fps based on 2-second interval
                statusElement.textContent = `${fps} fps`;
            }

        } catch (error) {
            console.error('Error sending frame:', error);
        }
    }

    async manualVerification() {
        if (!window.webcamManager || !window.webcamManager.isActive) {
            this.showAlert('Please start camera first.', 'warning');
            return;
        }

        const frame = window.webcamManager.captureFrame();
        if (!frame) {
            this.showAlert('Failed to capture frame.', 'error');
            return;
        }

        try {
            const response = await fetch(`${this.apiBase}/monitoring/verify-face`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${localStorage.getItem('auth_token')}`
                },
                body: JSON.stringify({
                    session_id: this.sessionData.session_id,
                    face_image: frame
                })
            });

            const result = await response.json();

            if (response.ok) {
                this.showAlert(`Manual verification: ${result.verified ? 'Success' : 'Failed'} (${result.match_percentage}% match)`,
                             result.verified ? 'success' : 'warning');
            } else {
                throw new Error(result.error || 'Verification failed');
            }

        } catch (error) {
            console.error('Manual verification error:', error);
            this.showAlert('Manual verification failed.', 'error');
        }
    }

    reportIssue() {
        this.showAlert('Issue reported to proctor. They will review your session shortly.', 'info');
    }

    requestHelp() {
        this.showAlert('Help request sent. Proctor will assist you shortly.', 'info');
    }

    showAlert(message, type = 'info') {
        const alertContainer = document.getElementById('alert-container');

        const alert = document.createElement('div');
        alert.className = `${type}-message mb-4`;
        alert.innerHTML = `
            <div class="flex items-center">
                <i class="fas ${this.getAlertIconByType(type)} mr-2"></i>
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

    getAlertIconByType(type) {
        const icons = {
            'success': 'fa-check-circle',
            'error': 'fa-exclamation-circle',
            'warning': 'fa-exclamation-triangle',
            'info': 'fa-info-circle'
        };
        return icons[type] || 'fa-info-circle';
    }

    async completeExam() {
        // Clear timer
        if (this.timer) {
            clearInterval(this.timer);
        }

        // Stop monitoring
        this.stopMonitoring();

        try {
            const response = await fetch(`${this.apiBase}/exams/${this.sessionData.session_id}/complete`, {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${localStorage.getItem('auth_token')}`
                }
            });

            if (response.ok) {
                this.showAlert('Exam completed successfully!', 'success');
                setTimeout(() => {
                    window.location.href = 'index.html';
                }, 2000);
            } else {
                throw new Error('Failed to complete exam');
            }

        } catch (error) {
            console.error('Error completing exam:', error);
            this.showAlert('Error completing exam. Please try again.', 'error');
        }
    }

    stopMonitoring() {
        if (this.heartbeatInterval) {
            clearInterval(this.heartbeatInterval);
        }

        if (this.socket) {
            this.socket.emit('leave_monitoring', {
                session_id: this.sessionData.session_id
            });
            this.socket.disconnect();
        }

        this.isMonitoring = false;
    }

    logout() {
        if (confirm('Are you sure you want to logout? Your exam session will be terminated.')) {
            this.stopMonitoring();
            localStorage.removeItem('auth_token');
            localStorage.removeItem('user_data');
            localStorage.removeItem('user_type');
            window.location.href = 'index.html';
        }
    }
}

// Global exam manager instance
window.examManager = new ExamManager();

// Global functions
function selectOption(element) {
    // Remove selected class from all options
    document.querySelectorAll('.exam-option').forEach(opt => {
        opt.classList.remove('selected');
    });

    // Add selected class to clicked option
    element.classList.add('selected');

    // Check the radio button
    const radio = element.querySelector('input[type="radio"]');
    if (radio) {
        radio.checked = true;
    }
}