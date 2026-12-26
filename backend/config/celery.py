"""
Celery app definition. Task modules are added in the OCR-pipeline step
(scanning/tasks.py etc.) — this stub just makes `celery_app` importable
now so settings.py / manage.py work from day one.
"""
import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("legal_metrology_compliance")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
