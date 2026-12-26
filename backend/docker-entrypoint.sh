#!/bin/sh
# Load the seed data into MongoDB (each step runs only once), then serve the API.
set -e
python -m scripts.seed
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers
