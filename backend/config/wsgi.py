import os

from django.conf import settings
from django.core.wsgi import get_wsgi_application

from agent.rag.retriever import start_warmup

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
start_warmup(settings.FAISS_INDEX_PATH)
