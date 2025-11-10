// WebSocket Management JavaScript

class WebSocketManager {
    constructor() {
        this.socket = null;
        this.isConnected = false;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
        this.reconnectDelay = 1000;
        this.heartbeatInterval = null;
        this.messageQueue = [];
        this.eventHandlers = {};
    }

    connect(url, token) {
        this.url = url;
        this.token = token;

        try {
            this.socket = io(url, {
                auth: {
                    token: token
                },
                timeout: 10000,
                reconnection: false, // We'll handle reconnection manually
                transports: ['websocket', 'polling']
            });

            this.setupEventHandlers();
            this.connectToServer();

        } catch (error) {
            console.error('WebSocket connection error:', error);
            this.handleError(error);
        }
    }

    setupEventHandlers() {
        this.socket.on('connect', () => {
            console.log('WebSocket connected successfully');
            this.isConnected = true;
            this.reconnectAttempts = 0;
            this.reconnectDelay = 1000;

            // Process queued messages
            this.processMessageQueue();

            // Start heartbeat
            this.startHeartbeat();

            // Trigger connected event
            this.trigger('connected');
        });

        this.socket.on('disconnect', (reason) => {
            console.log('WebSocket disconnected:', reason);
            this.isConnected = false;
            this.stopHeartbeat();

            // Trigger disconnected event
            this.trigger('disconnected', { reason });

            // Attempt to reconnect
            this.attemptReconnect();
        });

        this.socket.on('connect_error', (error) => {
            console.error('WebSocket connection error:', error);
            this.handleError(error);
            this.trigger('error', { type: 'connection_error', error });
        });

        this.socket.on('error', (error) => {
            console.error('WebSocket error:', error);
            this.handleError(error);
            this.trigger('error', { type: 'socket_error', error });
        });

        // Handle generic events
        this.socket.onAny((eventName, ...args) => {
            this.trigger(eventName, ...args);
        });
    }

    connectToServer() {
        // The connection is already established in the connect method
        // This is a placeholder for any additional connection setup
    }

    attemptReconnect() {
        if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            console.error('Max reconnection attempts reached');
            this.trigger('reconnect_failed');
            return;
        }

        this.reconnectAttempts++;
        const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1);

        console.log(`Attempting to reconnect (${this.reconnectAttempts}/${this.maxReconnectAttempts}) in ${delay}ms`);

        setTimeout(() => {
            if (this.socket) {
                this.socket.connect();
            }
        }, delay);
    }

    startHeartbeat() {
        if (this.heartbeatInterval) {
            clearInterval(this.heartbeatInterval);
        }

        this.heartbeatInterval = setInterval(() => {
            if (this.isConnected) {
                this.sendHeartbeat();
            }
        }, 30000); // Every 30 seconds
    }

    stopHeartbeat() {
        if (this.heartbeatInterval) {
            clearInterval(this.heartbeatInterval);
            this.heartbeatInterval = null;
        }
    }

    sendHeartbeat() {
        this.emit('heartbeat', {
            timestamp: Date.now(),
            client_id: this.getClientId()
        });
    }

    getClientId() {
        // Generate or retrieve a client ID
        if (!this.clientId) {
            this.clientId = 'client_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
        }
        return this.clientId;
    }

    emit(eventName, data) {
        if (this.isConnected && this.socket) {
            this.socket.emit(eventName, data);
        } else {
            // Queue the message for when connection is restored
            this.messageQueue.push({ eventName, data });
            console.warn('WebSocket not connected. Message queued:', eventName);
        }
    }

    on(eventName, handler) {
        if (!this.eventHandlers[eventName]) {
            this.eventHandlers[eventName] = [];
        }
        this.eventHandlers[eventName].push(handler);

        // Set up socket listener
        if (this.socket) {
            this.socket.on(eventName, handler);
        }
    }

    off(eventName, handler) {
        if (this.eventHandlers[eventName]) {
            const index = this.eventHandlers[eventName].indexOf(handler);
            if (index > -1) {
                this.eventHandlers[eventName].splice(index, 1);
            }
        }

        // Remove socket listener
        if (this.socket) {
            this.socket.off(eventName, handler);
        }
    }

    trigger(eventName, ...args) {
        if (this.eventHandlers[eventName]) {
            this.eventHandlers[eventName].forEach(handler => {
                try {
                    handler(...args);
                } catch (error) {
                    console.error('Error in event handler for', eventName, ':', error);
                }
            });
        }
    }

    processMessageQueue() {
        while (this.messageQueue.length > 0) {
            const message = this.messageQueue.shift();
            this.emit(message.eventName, message.data);
        }
    }

    disconnect() {
        this.stopHeartbeat();

        if (this.socket) {
            this.socket.disconnect();
            this.socket = null;
        }

        this.isConnected = false;
        this.messageQueue = [];
    }

    getStatus() {
        return {
            isConnected: this.isConnected,
            reconnectAttempts: this.reconnectAttempts,
            queuedMessages: this.messageQueue.length,
            clientId: this.getClientId()
        };
    }

    handleError(error) {
        // Handle different types of errors
        if (error.message) {
            console.error('WebSocket error:', error.message);
        }

        // You could also implement error reporting or user notifications here
    }

    // Utility methods for common WebSocket operations
    joinRoom(room) {
        this.emit('join_room', { room });
    }

    leaveRoom(room) {
        this.emit('leave_room', { room });
    }

    sendPing() {
        this.emit('ping', { timestamp: Date.now() });
    }

    // Get connection quality metrics
    getConnectionMetrics() {
        return {
            status: this.isConnected ? 'connected' : 'disconnected',
            reconnectAttempts: this.reconnectAttempts,
            maxReconnectAttempts: this.maxReconnectAttempts,
            queuedMessages: this.messageQueue.length,
            uptime: this.isConnected ? Date.now() - this.connectionStartTime : 0,
            lastActivity: this.lastActivity || 0
        };
    }
}

// Utility functions for common WebSocket patterns
function createWebSocketManager(url, token) {
    return new WebSocketManager(url, token);
}

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = WebSocketManager;
}

// Example usage:
// const wsManager = createWebSocketManager('ws://localhost:5000/ws', 'your-jwt-token');
// wsManager.on('connected', () => console.log('Connected!'));
// wsManager.on('message', (data) => console.log('Received:', data));
// wsManager.emit('chat_message', { text: 'Hello!' });