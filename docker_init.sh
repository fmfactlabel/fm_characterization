#!/bin/sh

# Serve the static files also under the base path, when there is one
if [ -n "$FLASK_BASE_PATH" ]; then
    ln -sfn /app/web "/app/web/$FLASK_BASE_PATH"
fi

# Each label is generated in a thread and may take a while: no worker timeout.
# (The time of the analysis itself is limited by FMFACTLABEL_TIMEOUT, in seconds.)
exec gunicorn --chdir /app/web --bind "0.0.0.0:${PORT:-5000}" --workers 2 --threads 8 --timeout 0 flask_app:app
