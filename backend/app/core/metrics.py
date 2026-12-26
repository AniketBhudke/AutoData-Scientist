from collections import deque
from threading import Lock
from time import time

_STARTED_AT = time()
_MAX_SAMPLES = 50_000
# Each entry: (timestamp, status_code, latency_ms, path)
_requests: deque[tuple[float, int, float, str]] = deque()
_lock = Lock()


def record_request(status_code: int, latency_ms: float = 0.0, path: str = "") -> None:
    now = time()
    with _lock:
        _requests.append((now, status_code, float(latency_ms), path))
        cutoff = now - (90 * 24 * 60 * 60)
        while len(_requests) > _MAX_SAMPLES or (_requests and _requests[0][0] < cutoff):
            _requests.popleft()


def request_metrics(days: int = 30) -> dict:
    cutoff = time() - (days * 24 * 60 * 60)
    with _lock:
        rows = [(stamp, status, lat, path) for stamp, status, lat, path in _requests if stamp >= cutoff]
    total = len(rows)
    failed = sum(status >= 400 for _, status, _, _ in rows)
    latencies = sorted(lat for _, _, lat, _ in rows if lat >= 0)
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    p95_idx = min(len(latencies) - 1, int(len(latencies) * 0.95)) if latencies else 0
    p95_latency = round(latencies[p95_idx], 2) if latencies else 0.0
    return {
        "requests": total,
        "failed_requests": failed,
        "success_rate": round((1 - failed / total) * 100, 2) if total else 100.0,
        "avg_latency_ms": avg_latency,
        "p95_latency_ms": p95_latency,
        "status_2xx": sum(200 <= status < 300 for _, status, _, _ in rows),
        "status_3xx": sum(300 <= status < 400 for _, status, _, _ in rows),
        "status_4xx": sum(400 <= status < 500 for _, status, _, _ in rows),
        "status_5xx": sum(status >= 500 for _, status, _, _ in rows),
        "upload_failures": sum(status >= 400 and "/upload" in path for _, status, _, path in rows),
        "ml_failures": sum(status >= 400 and "/api/ml/train" in path for _, status, _, path in rows),
        "uptime_seconds": int(time() - _STARTED_AT),
    }
