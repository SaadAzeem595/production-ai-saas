#!/bin/bash
python -m uvicorn app:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log --timeout-keep-alive 120