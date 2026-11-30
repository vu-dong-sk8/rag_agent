import os

from django.conf import settings
from django.core.asgi import get_asgi_application

from agent.rag.retriever import start_warmup

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_asgi_application()
start_warmup(settings.FAISS_INDEX_PATH)
