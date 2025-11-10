-- E-Proctoring System Database Schema
-- Generated for PostgreSQL/MySQL compatible syntax

-- Create database if it doesn't exist (MySQL syntax)
-- CREATE DATABASE IF NOT EXISTS proctoring_db;
-- USE proctoring_db;

-- Users table for storing student and admin information
CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    student_id VARCHAR(50) UNIQUE NOT NULL,
    face_encodings JSON NOT NULL,
    face_image_path VARCHAR(500),
    is_admin BOOLEAN DEFAULT FALSE,
    is_active BOOLEAN DEFAULT TRUE,
    email_verified BOOLEAN DEFAULT FALSE,
    last_login TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Exam sessions table for managing active examinations
CREATE TABLE IF NOT EXISTS exam_sessions (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    exam_id VARCHAR(100) NOT NULL,
    exam_title VARCHAR(200) NOT NULL,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP,
    duration_minutes INTEGER NOT NULL,
    status VARCHAR(20) DEFAULT 'active',
    webcam_enabled BOOLEAN DEFAULT TRUE,
    monitoring_active BOOLEAN DEFAULT TRUE,
    termination_reason VARCHAR(200),
    face_verified_at TIMESTAMP,
    last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    frames_processed INTEGER DEFAULT 0,
    verification_score DECIMAL(5,4),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Incidents table for logging suspicious activities
CREATE TABLE IF NOT EXISTS incidents (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL,
    user_id VARCHAR(36) NOT NULL,
    type VARCHAR(50) NOT NULL,
    severity VARCHAR(20) NOT NULL,
    confidence_score DECIMAL(5,4),
    timestamp TIMESTAMP NOT NULL,
    evidence_image_path VARCHAR(500),
    description TEXT,
    frame_data JSON,
    system_info JSON,
    is_resolved BOOLEAN DEFAULT FALSE,
    resolution_notes TEXT,
    resolved_by VARCHAR(36),
    resolved_at TIMESTAMP,
    auto_resolved BOOLEAN DEFAULT FALSE,
    false_positive BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES exam_sessions(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (resolved_by) REFERENCES users(id) ON DELETE SET NULL
);

-- System settings table for configuration
CREATE TABLE IF NOT EXISTS system_settings (
    id VARCHAR(36) PRIMARY KEY,
    setting_key VARCHAR(100) UNIQUE NOT NULL,
    setting_value TEXT NOT NULL,
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_student_id ON users(student_id);
CREATE INDEX IF NOT EXISTS idx_users_is_active ON users(is_active);

CREATE INDEX IF NOT EXISTS idx_exam_sessions_user_id ON exam_sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_exam_sessions_status ON exam_sessions(status);
CREATE INDEX IF NOT EXISTS idx_exam_sessions_start_time ON exam_sessions(start_time);
CREATE INDEX IF NOT EXISTS idx_exam_sessions_end_time ON exam_sessions(end_time);

CREATE INDEX IF NOT EXISTS idx_incidents_session_id ON incidents(session_id);
CREATE INDEX IF NOT EXISTS idx_incidents_user_id ON incidents(user_id);
CREATE INDEX IF NOT EXISTS idx_incidents_type ON incidents(type);
CREATE INDEX IF NOT EXISTS idx_incidents_severity ON incidents(severity);
CREATE INDEX IF NOT EXISTS idx_incidents_timestamp ON incidents(timestamp);
CREATE INDEX IF NOT EXISTS idx_incidents_is_resolved ON incidents(is_resolved);

CREATE INDEX IF NOT EXISTS idx_system_settings_key ON system_settings(setting_key);

-- Insert default system settings
INSERT INTO system_settings (id, setting_key, setting_value, description) VALUES
('default-1', 'face_recognition_threshold', '0.6', 'Minimum confidence score for face recognition'),
('default-2', 'frame_capture_interval', '2', 'Seconds between frame captures'),
('default-3', 'max_incidents_per_session', '10', 'Maximum incidents before auto-termination'),
('default-4', 'websocket_timeout', '30', 'WebSocket connection timeout in seconds'),
('default-5', 'evidence_retention_days', '90', 'Days to keep evidence images'),
('default-6', 'max_concurrent_sessions', '50', 'Maximum concurrent exam sessions'),
('default-7', 'alert_email_enabled', 'false', 'Enable email alerts for critical incidents'),
('default-8', 'auto_terminate_threshold', '5', 'Critical incidents before auto-termination'),
('default-9', 'face_match_minimum_confidence', '0.65', 'Minimum confidence for face matching'),
('default-10', 'session_timeout_minutes', '240', 'Maximum session duration in minutes')
ON CONFLICT (setting_key) DO NOTHING;

-- Create a default admin user (password: admin123)
-- This should be changed in production
INSERT INTO users (id, name, email, password_hash, student_id, face_encodings, is_admin, is_active, email_verified) VALUES
('admin-default', 'System Administrator', 'admin@eproctor.com', '$2b$12$rQvK4K8Y.K.1K.KY.KY.KYuK8Y.K.1K.KY.KY.KYuK8Y.K.1K.KYO', 'ADMIN001', '[]', TRUE, TRUE, TRUE)
ON CONFLICT (email) DO NOTHING;

-- Create triggers for updated_at timestamps (PostgreSQL syntax)
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_exam_sessions_updated_at BEFORE UPDATE ON exam_sessions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_incidents_updated_at BEFORE UPDATE ON incidents
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_system_settings_updated_at BEFORE UPDATE ON system_settings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Views for common queries
CREATE OR REPLACE VIEW active_exam_sessions AS
SELECT
    es.*,
    u.name as student_name,
    u.email as student_email,
    COUNT(i.id) as incident_count
FROM exam_sessions es
JOIN users u ON es.user_id = u.id
LEFT JOIN incidents i ON es.id = i.session_id AND i.is_resolved = FALSE
WHERE es.status = 'active'
GROUP BY es.id, u.name, u.email;

CREATE OR REPLACE VIEW critical_incidents AS
SELECT
    i.*,
    u.name as student_name,
    u.email as student_email,
    es.exam_title,
    es.exam_id
FROM incidents i
JOIN users u ON i.user_id = u.id
JOIN exam_sessions es ON i.session_id = es.id
WHERE i.severity = 'critical' AND i.is_resolved = FALSE
ORDER BY i.timestamp DESC;

CREATE OR REPLACE VIEW user_statistics AS
SELECT
    u.id,
    u.name,
    u.email,
    COUNT(DISTINCT es.id) as total_sessions,
    COUNT(DISTINCT CASE WHEN es.status = 'completed' THEN es.id END) as completed_sessions,
    COUNT(DISTINCT CASE WHEN es.status = 'terminated' THEN es.id END) as terminated_sessions,
    COUNT(i.id) as total_incidents,
    COUNT(DISTINCT CASE WHEN i.severity = 'critical' THEN i.id END) as critical_incidents,
    MAX(es.start_time) as last_session_date
FROM users u
LEFT JOIN exam_sessions es ON u.id = es.user_id
LEFT JOIN incidents i ON es.id = i.session_id
GROUP BY u.id, u.name, u.email;