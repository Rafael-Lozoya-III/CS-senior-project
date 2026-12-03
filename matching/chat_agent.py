import json

from agents import Agent
from omniagents import function_tool

from accounts.models import Skill, StudentProfile
from matching.services import (
    rank_project_groups_for_student,
    serialize_project_group_recommendations,
)

TEAM_CHAT_INSTRUCTIONS = """
You help students find project groups that fit their skills and interests.

When a student asks for project recommendations, call recommend_groups. If they
mention a skill they want to improve, pass that skill as learning_goal. If the
skill is not in the available skills returned by the tool, ask them to choose an
available skill rather than guessing.

Explain recommendations only using the returned results. Treat missing core skills
as clear warnings, not as reasons to hide a project. State the missing skill and
the minimum level when the tool provides it.

If no recommendations are returned, say so and ask whether the student wants to
adjust their learning goal or interests.
"""


def build_team_chat_agent(user_id):
    @function_tool
    def recommend_groups(learning_goal: str = "") -> str:
        """Rank available project groups using the signed-in student's profile."""
        profile = StudentProfile.objects.get(user_id=user_id)
        learning_goal = learning_goal.strip()
        learning_goal_skill = None

        if learning_goal:
            learning_goal_skill = Skill.objects.filter(
                name__iexact=learning_goal
            ).first()
            if learning_goal_skill is None:
                available_skills = list(
                    Skill.objects.order_by("name").values_list("name", flat=True)
                )
                return json.dumps(
                    {
                        "error": "Choose a learning goal from the available skills.",
                        "available_learning_goal_skills": available_skills,
                    }
                )

        recommendations = rank_project_groups_for_student(
            profile,
            learning_goal_skill=learning_goal_skill,
        )
        return json.dumps(
            {
                "learning_goal": (
                    learning_goal_skill.name if learning_goal_skill else None
                ),
                "recommendations": serialize_project_group_recommendations(
                    recommendations,
                    learning_goal_skill=learning_goal_skill,
                ),
            }
        )

    return Agent(
        name="Team Match Assistant",
        instructions=TEAM_CHAT_INSTRUCTIONS,
        tools=[recommend_groups],
        model="gpt-6-luna",
    )
