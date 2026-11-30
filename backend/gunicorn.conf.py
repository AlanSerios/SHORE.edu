"""Gunicorn loads this from its working directory on Render."""


def post_worker_init(worker):
    # The application module is fully imported before starting DB/auth threads.
    from server import start_attendance_worker
    start_attendance_worker()
