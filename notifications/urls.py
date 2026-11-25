
from django.urls import path
from . import views

urlpatterns = [
    path(
        "",
        views.notification_list,
        name="notification_list",
    ),
    path(
        "read-all/",
        views.mark_all_notifications_read,
        name="mark_all_notifications_read",
    ),
    path(
        "<str:notification_id>/read/",
        views.mark_notification_read,
        name="mark_notification_read",
    ),
]
