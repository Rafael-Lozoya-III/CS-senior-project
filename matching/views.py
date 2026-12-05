import json

from agents import Runner as AgentRunner
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from accounts.models import StudentProfile

from .chat_agent import build_team_chat_agent

# Create your views here.


@login_required
@require_POST
def team_match_chat(request):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Send a valid JSON message."}, status=400)

    message = payload.get("message", "") if isinstance(payload, dict) else ""
    if not isinstance(message, str) or not message.strip():
        return JsonResponse({"error": "Enter a message first."}, status=400)
    message = message.strip()
    if len(message) > 2000:
        return JsonResponse(
            {"error": "Keep messages under 2,000 characters."},
            status=400,
        )

    try:
        assistant = build_team_chat_agent(request.user.pk)
        result = AgentRunner.run_sync(
            assistant,
            [{"role": "user", "content": message}],
        )
        reply = str(result.final_output).strip()
        if not reply:
            raise ValueError("The assistant returned an empty response.")
    except Exception:
        return JsonResponse(
            {
                "error": (
                    "Clippy is unavailable right now. "
                    "Please try again in a moment."
                )
            },
            status=502,
        )

    return JsonResponse({"reply": reply})
