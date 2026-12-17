import time
from app.state import cleanup
from app.config import limits

while True:
    try:
        cleanup()
    except Exception:
        print('{"event":"cleanup_failed"}', flush=True)
    time.sleep(limits["cleanupInterval"])
