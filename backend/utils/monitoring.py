"""Monitoring utilities for system health and performance tracking"""

import logging
import time
import psutil
import threading
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from collections import defaultdict, deque
from dataclasses import dataclass
from functools import wraps

from flask import current_app, g

logger = logging.getLogger(__name__)

@dataclass
class PerformanceMetric:
    """Performance metric data structure"""
    name: str
    value: float
    timestamp: datetime
    unit: str = ''
    tags: Dict[str, str] = None

class PerformanceMonitor:
    """Monitor system performance and application metrics"""

    def __init__(self, max_history: int = 1000):
        """Initialize performance monitor"""
        self.max_history = max_history
        self.metrics = defaultdict(lambda: deque(maxlen=max_history))
        self.counters = defaultdict(int)
        self.timers = {}
        self.lock = threading.Lock()
        self.start_time = datetime.utcnow()

    def record_metric(self, name: str, value: float, unit: str = '', tags: Dict[str, str] = None):
        """Record a performance metric"""
        with self.lock:
            metric = PerformanceMetric(
                name=name,
                value=value,
                timestamp=datetime.utcnow(),
                unit=unit,
                tags=tags or {}
            )
            self.metrics[name].append(metric)

    def increment_counter(self, name: str, value: int = 1, tags: Dict[str, str] = None):
        """Increment a counter metric"""
        with self.lock:
            self.counters[name] += value

    def start_timer(self, name: str) -> str:
        """Start a timer and return timer ID"""
        timer_id = f"{name}_{time.time()}"
        self.timers[timer_id] = time.time()
        return timer_id

    def end_timer(self, timer_id: str) -> Optional[float]:
        """End a timer and record duration"""
        if timer_id in self.timers:
            duration = time.time() - self.timers[timer_id]
            name = timer_id.rsplit('_', 1)[0]
            self.record_metric(f"{name}_duration", duration, 'seconds')
            del self.timers[timer_id]
            return duration
        return None

    def get_metrics_summary(self, name: str, minutes: int = 5) -> Dict[str, Any]:
        """Get summary statistics for a metric"""
        with self.lock:
            if name not in self.metrics:
                return {}

            cutoff_time = datetime.utcnow() - timedelta(minutes=minutes)
            recent_metrics = [
                m for m in self.metrics[name]
                if m.timestamp >= cutoff_time
            ]

            if not recent_metrics:
                return {}

            values = [m.value for m in recent_metrics]
            return {
                'count': len(values),
                'min': min(values),
                'max': max(values),
                'avg': sum(values) / len(values),
                'latest': values[-1],
                'unit': recent_metrics[-1].unit
            }

    def get_all_metrics(self) -> Dict[str, Any]:
        """Get all current metrics"""
        with self.lock:
            result = {
                'uptime_seconds': (datetime.utcnow() - self.start_time).total_seconds(),
                'metrics': {},
                'counters': dict(self.counters)
            }

            for name, metric_deque in self.metrics.items():
                if metric_deque:
                    latest = metric_deque[-1]
                    result['metrics'][name] = {
                        'latest': latest.value,
                        'unit': latest.unit,
                        'timestamp': latest.timestamp.isoformat(),
                        'count': len(metric_deque)
                    }

            return result

# Global performance monitor instance
performance_monitor = PerformanceMonitor()

def monitor_performance(metric_name: str = None):
    """Decorator to monitor function performance"""
    def decorator(func):
        name = metric_name or f"{func.__module__}.{func.__name__}"

        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                performance_monitor.increment_counter(f"{name}_success")
                return result
            except Exception as e:
                performance_monitor.increment_counter(f"{name}_error")
                raise
            finally:
                duration = time.time() - start_time
                performance_monitor.record_metric(f"{name}_duration", duration, 'seconds')

        return wrapper
    return decorator

def track_request():
    """Track request metrics (called before each request)"""
    g.start_time = time.time()
    g.request_id = performance_monitor.start_timer('request')

def record_request_metrics(response):
    """Record request metrics (called after each request)"""
    if hasattr(g, 'request_id'):
        performance_monitor.end_timer(g.request_id)

    if hasattr(g, 'start_time'):
        duration = time.time() - g.start_time
        performance_monitor.record_metric('request_duration', duration, 'seconds')

    performance_monitor.increment_counter('requests_total')
    performance_monitor.increment_counter(f'requests_{response.status_code}')

    return response

class HealthChecker:
    """Check system health and dependencies"""

    def __init__(self):
        """Initialize health checker"""
        self.checks = {}
        self.last_results = {}

    def register_check(self, name: str, check_func, critical: bool = True):
        """Register a health check"""
        self.checks[name] = {
            'func': check_func,
            'critical': critical
        }

    def run_check(self, name: str) -> Dict[str, Any]:
        """Run a specific health check"""
        if name not in self.checks:
            return {
                'status': 'error',
                'message': f'Check {name} not found'
            }

        try:
            start_time = time.time()
            result = self.checks[name]['func']()
            duration = time.time() - start_time

            # Normalize result
            if isinstance(result, bool):
                status = 'healthy' if result else 'unhealthy'
                result = {'status': status}
            elif isinstance(result, str):
                result = {'status': 'unknown', 'message': result}
            elif not isinstance(result, dict):
                result = {'status': 'unknown', 'data': result}

            result.update({
                'duration_seconds': duration,
                'timestamp': datetime.utcnow().isoformat(),
                'critical': self.checks[name]['critical']
            })

            self.last_results[name] = result
            return result

        except Exception as e:
            error_result = {
                'status': 'error',
                'message': str(e),
                'duration_seconds': time.time() - start_time,
                'timestamp': datetime.utcnow().isoformat(),
                'critical': self.checks[name]['critical']
            }
            self.last_results[name] = error_result
            return error_result

    def run_all_checks(self) -> Dict[str, Any]:
        """Run all registered health checks"""
        results = {}
        overall_status = 'healthy'
        critical_failures = 0

        for name in self.checks:
            results[name] = self.run_check(name)
            if results[name]['critical'] and results[name]['status'] != 'healthy':
                critical_failures += 1
                overall_status = 'unhealthy'

        return {
            'overall_status': overall_status,
            'critical_failures': critical_failures,
            'total_checks': len(self.checks),
            'timestamp': datetime.utcnow().isoformat(),
            'checks': results
        }

# Global health checker instance
health_checker = HealthChecker()

def register_default_health_checks():
    """Register default health checks"""
    from backend.utils.database import DatabaseManager

    # Database health check
    def check_database():
        return DatabaseManager.check_connection()

    health_checker.register_check('database', check_database, critical=True)

    # Memory usage check
    def check_memory():
        memory = psutil.virtual_memory()
        if memory.percent > 90:
            return {
                'status': 'warning',
                'message': f'High memory usage: {memory.percent:.1f}%',
                'memory_percent': memory.percent
            }
        return {
            'status': 'healthy',
            'memory_percent': memory.percent
        }

    health_checker.register_check('memory', check_memory, critical=False)

    # Disk space check
    def check_disk():
        disk = psutil.disk_usage('/')
        percent_used = (disk.used / disk.total) * 100
        if percent_used > 90:
            return {
                'status': 'warning',
                'message': f'High disk usage: {percent_used:.1f}%',
                'disk_percent': percent_used
            }
        return {
            'status': 'healthy',
            'disk_percent': percent_used
        }

    health_checker.register_check('disk', check_disk, critical=False)

    # Upload folder check
    def check_upload_folder():
        try:
            upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
            if not os.path.exists(upload_folder):
                return {
                    'status': 'error',
                    'message': 'Upload folder does not exist'
                }

            # Check write permissions
            test_file = os.path.join(upload_folder, '.health_check')
            try:
                with open(test_file, 'w') as f:
                    f.write('test')
                os.remove(test_file)
                return {'status': 'healthy'}
            except IOError:
                return {
                    'status': 'error',
                    'message': 'Cannot write to upload folder'
                }
        except Exception as e:
            return {
                'status': 'error',
                'message': str(e)
            }

    health_checker.register_check('upload_folder', check_upload_folder, critical=True)

class AlertManager:
    """Manage system alerts and notifications"""

    def __init__(self):
        """Initialize alert manager"""
        self.alert_rules = {}
        self.active_alerts = {}
        self.alert_history = deque(maxlen=1000)

    def add_alert_rule(self, name: str, condition_func, severity: str = 'warning',
                      message: str = None, cooldown_minutes: int = 5):
        """Add an alert rule"""
        self.alert_rules[name] = {
            'condition': condition_func,
            'severity': severity,
            'message': message or f"Alert rule {name} triggered",
            'cooldown_minutes': cooldown_minutes,
            'last_triggered': None
        }

    def check_alert_rules(self):
        """Check all alert rules and trigger alerts if conditions are met"""
        current_time = datetime.utcnow()

        for name, rule in self.alert_rules.items():
            try:
                # Check cooldown period
                if (rule['last_triggered'] and
                    (current_time - rule['last_triggered']).total_seconds() < rule['cooldown_minutes'] * 60):
                    continue

                # Check condition
                if rule['condition']():
                    self._trigger_alert(name, rule)
                    rule['last_triggered'] = current_time

            except Exception as e:
                logger.error(f"Error checking alert rule {name}: {e}")

    def _trigger_alert(self, name: str, rule: Dict[str, Any]):
        """Trigger an alert"""
        alert = {
            'id': f"{name}_{int(time.time())}",
            'name': name,
            'severity': rule['severity'],
            'message': rule['message'],
            'timestamp': datetime.utcnow().isoformat()
        }

        self.active_alerts[name] = alert
        self.alert_history.append(alert)

        # Log alert
        logger.warning(f"Alert triggered: {name} - {rule['message']}")

        # Here you could add additional notification methods:
        # - Send email
        # - Send Slack message
        # - Send webhook notification

    def resolve_alert(self, name: str):
        """Resolve an active alert"""
        if name in self.active_alerts:
            del self.active_alerts[name]
            logger.info(f"Alert resolved: {name}")

    def get_active_alerts(self) -> List[Dict[str, Any]]:
        """Get all active alerts"""
        return list(self.active_alerts.values())

    def get_alert_history(self, hours: int = 24) -> List[Dict[str, Any]]:
        """Get alert history"""
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)
        return [
            alert for alert in self.alert_history
            if datetime.fromisoformat(alert['timestamp']) >= cutoff_time
        ]

# Global alert manager instance
alert_manager = AlertManager()

def register_default_alert_rules():
    """Register default alert rules"""
    # High memory usage alert
    def memory_condition():
        memory = psutil.virtual_memory()
        return memory.percent > 85

    alert_manager.add_alert_rule(
        'high_memory',
        memory_condition,
        'warning',
        'High memory usage detected',
        cooldown_minutes=10
    )

    # High disk usage alert
    def disk_condition():
        disk = psutil.disk_usage('/')
        return (disk.used / disk.total) * 100 > 85

    alert_manager.add_alert_rule(
        'high_disk',
        disk_condition,
        'warning',
        'High disk usage detected',
        cooldown_minutes=30
    )

    # Database connection alert
    def database_condition():
        from backend.utils.database import DatabaseManager
        return not DatabaseManager.check_connection()

    alert_manager.add_alert_rule(
        'database_error',
        database_condition,
        'critical',
        'Database connection failed',
        cooldown_minutes=5
    )

def get_system_metrics() -> Dict[str, Any]:
    """Get comprehensive system metrics"""
    try:
        # CPU metrics
        cpu_percent = psutil.cpu_percent(interval=1)
        cpu_count = psutil.cpu_count()
        cpu_freq = psutil.cpu_freq()

        # Memory metrics
        memory = psutil.virtual_memory()
        swap = psutil.swap_memory()

        # Disk metrics
        disk = psutil.disk_usage('/')

        # Network metrics
        network = psutil.net_io_counters()

        # Process metrics
        process_count = len(psutil.pids())

        # System load (Linux/Unix)
        try:
            load_avg = psutil.getloadavg()
        except AttributeError:
            load_avg = [0, 0, 0]

        return {
            'timestamp': datetime.utcnow().isoformat(),
            'cpu': {
                'percent': cpu_percent,
                'count': cpu_count,
                'frequency_mhz': cpu_freq.current if cpu_freq else 0
            },
            'memory': {
                'total_gb': round(memory.total / (1024**3), 2),
                'available_gb': round(memory.available / (1024**3), 2),
                'used_gb': round(memory.used / (1024**3), 2),
                'percent': memory.percent
            },
            'swap': {
                'total_gb': round(swap.total / (1024**3), 2),
                'used_gb': round(swap.used / (1024**3), 2),
                'percent': swap.percent
            },
            'disk': {
                'total_gb': round(disk.total / (1024**3), 2),
                'used_gb': round(disk.used / (1024**3), 2),
                'free_gb': round(disk.free / (1024**3), 2),
                'percent': round((disk.used / disk.total) * 100, 2)
            },
            'network': {
                'bytes_sent': network.bytes_sent,
                'bytes_recv': network.bytes_recv,
                'packets_sent': network.packets_sent,
                'packets_recv': network.packets_recv
            },
            'processes': {
                'count': process_count,
                'load_average': {
                    '1min': load_avg[0],
                    '5min': load_avg[1],
                    '15min': load_avg[2]
                }
            }
        }

    except Exception as e:
        logger.error(f"Error getting system metrics: {e}")
        return {'error': str(e), 'timestamp': datetime.utcnow().isoformat()}