from django.db.models import Q
from .models import PrivateConversation, PrivateMessage


def unread_messages(request):
    count = 0

    if request.user.is_authenticated:

        conversation_ids = list(
            PrivateConversation.objects.filter(
                Q(participant_one=request.user)
                | Q(participant_two=request.user),
                status="accepted",
            ).values_list("pk", flat=True)
        )

        count = PrivateMessage.objects.filter(
            conversation_id__in=conversation_ids,
            is_read=False,
        ).exclude(
            sender=request.user
        ).count()

    return {
        "unread_message_count": count,
    }