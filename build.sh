#!/usr/bin/env bash
set -o errexit

npm --prefix frontend ci
npm --prefix frontend run build

pip install --upgrade pip
pip install -r backend/requirements.txt
python backend/manage.py collectstatic --noinput
