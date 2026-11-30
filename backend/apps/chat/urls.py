from django.urls import path

from .views import chat, stop_chat

urlpatterns = [
    path("", chat, name="chat"),
    path("<uuid:session_id>/<uuid:turn_id>/stop/", stop_chat, name="chat-stop"),
]
