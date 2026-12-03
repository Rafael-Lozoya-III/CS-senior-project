from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase
import factory
import json
from types import SimpleNamespace
from unittest.mock import patch

from accounts.models import (
    Project,
    ProjectSkillRequirement,
    Skill,
    StudentProfile,
    StudentSkill,
)
from matching.services import (
    rank_candidates,
    rank_project_candidates,
    rank_project_groups_for_student,
)
from matching import views


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    username = factory.Sequence(lambda n: f"user{n}")


class SkillFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Skill

    name = factory.Sequence(lambda n: f"Skill {n}")


class StudentProfileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = StudentProfile

    user = factory.SubFactory(UserFactory)


class StudentSkillFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = StudentSkill

    student = factory.SubFactory(StudentProfileFactory)
    skill = factory.SubFactory(SkillFactory)
    level = 1


class ProjectFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Project

    title = factory.Sequence(lambda n: f"Project {n}")
    description = "Test project"
    creator = factory.SubFactory(UserFactory)


class ProjectSkillRequirementFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProjectSkillRequirement

    project = factory.SubFactory(ProjectFactory)
    skill = factory.SubFactory(SkillFactory)
    min_level = 1
    is_core = False


class MatchingAlgorithmTests(TestCase):
    def test_scores_core_and_supporting_skills(self):
        project = ProjectFactory()
        python = SkillFactory(name="Python")
        design = SkillFactory(name="Design")
        candidate = StudentProfileFactory()
        StudentSkillFactory(student=candidate, skill=python, level=3)
        StudentSkillFactory(student=candidate, skill=design, level=3)

        ProjectSkillRequirementFactory(
            project=project,
            skill=python,
            min_level=1,
            is_core=True,
        )
        ProjectSkillRequirementFactory(
            project=project,
            skill=design,
            min_level=2,
        )

        result = rank_candidates(
            [candidate],
            project.skill_requirements.select_related("skill"),
        )[0]

        self.assertTrue(result.eligible)
        self.assertEqual(result.score, 14)
        self.assertEqual(result.supporting_total, 1)
        self.assertEqual(result.matched_supporting, ["Design"])
        self.assertEqual(result.missing_core, [])

    def test_missing_core_makes_candidate_ineligible_and_ranks_eligible_first(self):
        project = ProjectFactory()
        python = SkillFactory(name="Python")
        sql = SkillFactory(name="SQL")
        design = SkillFactory(name="Design")
        eligible = StudentProfileFactory()
        ineligible = StudentProfileFactory()

        StudentSkillFactory(student=eligible, skill=python, level=1)
        StudentSkillFactory(student=eligible, skill=sql, level=1)
        StudentSkillFactory(student=ineligible, skill=design, level=3)

        ProjectSkillRequirementFactory(
            project=project, skill=python, is_core=True
        )
        ProjectSkillRequirementFactory(
            project=project, skill=sql, is_core=True
        )
        ProjectSkillRequirementFactory(project=project, skill=design)

        results = rank_candidates(
            [ineligible, eligible],
            project.skill_requirements.select_related("skill"),
        )

        self.assertEqual(
            [result.student for result in results],
            [eligible, ineligible],
        )
        self.assertTrue(results[0].eligible)
        self.assertFalse(results[1].eligible)
        self.assertEqual(results[1].missing_core, ["Python", "SQL"])
        self.assertEqual(results[1].score, 14)

    def test_team_coverage_removes_supporting_skill_and_excludes_member(self):
        project = ProjectFactory()
        design = SkillFactory(name="Design")
        research = SkillFactory(name="Research")
        member = StudentProfileFactory()
        candidate = StudentProfileFactory()

        StudentSkillFactory(student=member, skill=design, level=2)
        StudentSkillFactory(student=candidate, skill=design, level=3)
        StudentSkillFactory(student=candidate, skill=research, level=2)

        ProjectSkillRequirementFactory(
            project=project,
            skill=design,
            min_level=2,
        )
        ProjectSkillRequirementFactory(project=project, skill=research)

        results = rank_candidates(
            [member, candidate],
            project.skill_requirements.select_related("skill"),
            team_members=[member],
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].student, candidate)
        self.assertEqual(results[0].score, 12)
        self.assertEqual(results[0].supporting_total, 1)
        self.assertEqual(results[0].matched_supporting, ["Research"])

    def test_project_wrapper_uses_project_requirements(self):
        project = ProjectFactory()
        python = SkillFactory(name="Python")
        candidate = StudentProfileFactory()
        StudentSkillFactory(student=candidate, skill=python, level=2)
        ProjectSkillRequirementFactory(
            project=project,
            skill=python,
            min_level=2,
            is_core=True,
        )

        results = rank_project_candidates(project, [candidate])

        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].eligible)
        self.assertEqual(results[0].score, 0)
        self.assertEqual(results[0].missing_core, [])


class ProjectGroupRecommendationTests(TestCase):
    def test_recommends_project_that_uses_learning_goal_skill(self):
        project = ProjectFactory()
        unrelated_project = ProjectFactory()
        student = StudentProfileFactory()
        figma = SkillFactory(name="Figma")
        python = SkillFactory(name="Python")
        ProjectSkillRequirementFactory(
            project=project,
            skill=figma,
            min_level=1,
        )
        ProjectSkillRequirementFactory(
            project=unrelated_project,
            skill=python,
            min_level=1,
        )

        recommendations = rank_project_groups_for_student(
            student,
            learning_goal_skill=figma,
        )

        self.assertEqual(len(recommendations), 1)
        self.assertEqual(recommendations[0].project, project)
        self.assertTrue(recommendations[0].learning_goal_match)


class TeamMatchChatViewTests(SimpleTestCase):
    def setUp(self):
        self.request_factory = RequestFactory()
        self.user = SimpleNamespace(is_authenticated=True, pk="student-1")

    def make_request(self, message):
        request = self.request_factory.post(
            "/team-match/",
            data=json.dumps({"message": message}),
            content_type="application/json",
        )
        request.user = self.user
        request.session = {}
        return request

    def test_rejects_empty_message(self):
        with patch.object(views.StudentProfile.objects, "filter") as profile_filter:
            profile_filter.return_value.exists.return_value = True
            response = views.team_match_chat(self.make_request("  "))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.content), {"error": "Enter a message first."})

    def test_returns_assistant_reply_without_persisting_chat_history(self):
        request = self.make_request("Find a team where I can improve Python.")
        result = SimpleNamespace(final_output="Try the Python project team.")

        with (
            patch.object(views.StudentProfile.objects, "filter") as profile_filter,
            patch("matching.views.build_team_chat_agent", return_value=object()),
            patch("matching.views.AgentRunner.run_sync", return_value=result) as run_sync,
        ):
            profile_filter.return_value.exists.return_value = True
            response = views.team_match_chat(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            json.loads(response.content),
            {"reply": "Try the Python project team."},
        )
        self.assertNotIn("team_match_chat_history", request.session)
        run_sync.assert_called_once_with(
            run_sync.call_args.args[0],
            [{"role": "user", "content": "Find a team where I can improve Python."}],
        )
