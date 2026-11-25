
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Notification



@login_required
def notification_list(request):
    notifications = Notification.objects.filter(
        recipient=request.user
    ).order_by("-created_at")

    unread_notifications = notifications.filter(is_read=False)
    read_notifications = notifications.filter(is_read=True)

    return render(
        request,
        "notifications/notification_list.html",
        {
            "notifications": notifications,
            "unread_notifications": unread_notifications,
            "read_notifications": read_notifications,
            "unread_count": unread_notifications.count(),
            "read_count": read_notifications.count(),
        },
    )


@login_required
@require_POST
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(
        Notification,
        id=notification_id,
        recipient=request.user,
    )

    notification.is_read = True
    notification.save(update_fields=["is_read"])

    return redirect("notification_list")

@login_required
@require_POST
def mark_all_notifications_read(request):
    Notification.objects.filter(
        recipient=request.user,
        is_read=False,
    ).update(is_read=True)

    return redirect("notification_list")
