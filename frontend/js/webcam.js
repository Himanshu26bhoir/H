// Webcam Management JavaScript

class WebcamManager {
    constructor() {
        this.stream = null;
        this.video = document.getElementById('webcam-video');
        this.isActive = false;
        this.captureInterval = null;
        this.capturedFrames = 0;
    }

    async start() {
        try {
            // Get user media
            this.stream = await navigator.mediaDevices.getUserMedia({
                video: {
                    width: { ideal: 640 },
                    height: { ideal: 480 },
                    facingMode: 'user'
                },
                audio: false
            });

            // Set video source
            this.video.srcObject = this.stream;

            // Wait for video to be ready
            await new Promise((resolve) => {
                this.video.onloadedmetadata = resolve;
            });

            this.isActive = true;
            this.updateUI();

            // Start periodic frame capture
            this.startFrameCapture();

            return true;

        } catch (error) {
            console.error('Error accessing webcam:', error);
            this.showError('Failed to access camera. Please ensure you have granted camera permissions.');
            return false;
        }
    }

    stop() {
        if (this.stream) {
            this.stream.getTracks().forEach(track => track.stop());
            this.stream = null;
        }

        this.video.srcObject = null;
        this.isActive = false;
        this.stopFrameCapture();
        this.updateUI();
    }

    captureFrame() {
        if (!this.isActive || !this.video.videoWidth) {
            return null;
        }

        const canvas = document.createElement('canvas');
        canvas.width = this.video.videoWidth;
        canvas.height = this.video.videoHeight;
        const context = canvas.getContext('2d');

        // Draw current video frame to canvas
        context.drawImage(this.video, 0, 0, canvas.width, canvas.height);

        // Convert to base64
        return canvas.toDataURL('image/jpeg', 0.8);
    }

    startFrameCapture() {
        // Capture frame every 2 seconds (configurable)
        this.captureInterval = setInterval(() => {
            if (this.isActive) {
                const frame = this.captureFrame();
                if (frame) {
                    this.capturedFrames++;
                    this.onFrameCaptured(frame);
                }
            }
        }, 2000);
    }

    stopFrameCapture() {
        if (this.captureInterval) {
            clearInterval(this.captureInterval);
            this.captureInterval = null;
        }
    }

    onFrameCaptured(frame) {
        // This method will be overridden by the main application
        // to handle frame processing and WebSocket communication
        if (window.examManager) {
            window.examManager.processFrame(frame);
        }
    }

    updateUI() {
        const startButton = document.getElementById('start-camera');
        const stopButton = document.getElementById('stop-camera');
        const cameraIndicator = document.getElementById('camera-indicator');

        if (this.isActive) {
            startButton.classList.add('hidden');
            stopButton.classList.remove('hidden');
            cameraIndicator.classList.remove('indicator-gray');
            cameraIndicator.classList.add('indicator-green');
            this.video.classList.remove('webcam-offline');
        } else {
            startButton.classList.remove('hidden');
            stopButton.classList.add('hidden');
            cameraIndicator.classList.remove('indicator-green');
            cameraIndicator.classList.add('indicator-gray');
            this.video.classList.add('webcam-offline');
        }
    }

    showError(message) {
        if (window.examManager) {
            window.examManager.showAlert(message, 'error');
        }
    }

    getStatus() {
        return {
            isActive: this.isActive,
            capturedFrames: this.capturedFrames,
            videoWidth: this.video.videoWidth,
            videoHeight: this.video.videoHeight
        };
    }
}

// Global webcam manager instance
window.webcamManager = new WebcamManager();

// Global functions for button clicks
async function startCamera() {
    const button = document.getElementById('start-camera');
    button.disabled = true;
    button.innerHTML = '<i class="fas fa-spinner fa-spin mr-2"></i>Starting...';

    const success = await window.webcamManager.start();

    button.disabled = false;
    if (!success) {
        button.innerHTML = '<i class="fas fa-video mr-2"></i>Start Camera';
    }
}

function stopCamera() {
    window.webcamManager.stop();
}

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = WebcamManager;
}