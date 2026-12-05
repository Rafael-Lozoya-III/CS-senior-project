
import json
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase

from accounts import views
from accounts.forms import ProjectForm
from accounts.models import (
    Project,
    ProjectApplication,
    ProjectSkillRequirement,
    Interest,
    Skill,
    StudentProfile,
)


class ProfileSuggestionViewTests(SimpleTestCase):
    def setUp(self):
        self.request_factory = RequestFactory()
        self.user = SimpleNamespace(is_authenticated=True)

    def make_request(self, resume=None):
        request = self.request_factory.post(
            "/profile/suggest/",
            {"resume": resume} if resume else {},
        )
        request.user = self.user
        return request

    def test_rejects_missing_resume(self):
        with patch.object(
            views.StudentProfile.objects, "filter"
        ) as profile_filter:
            profile_filter.return_value.exists.return_value = True
            response = views.suggest_profile(self.make_request())

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            json.loads(response.content),
            {"error": "Choose a resume first."},
        )

    def test_rejects_non_docx_resume(self):
        resume = SimpleUploadedFile("resume.txt", b"resume")

        with patch.object(
            views.StudentProfile.objects, "filter"
        ) as profile_filter:
            profile_filter.return_value.exists.return_value = True
            response = views.suggest_profile(
                self.make_request(resume)
            )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            json.loads(response.content),
            {"error": "Upload a Word document (.docx) resume."},
        )

    def test_returns_only_valid_catalog_suggestions(self):
        resume = SimpleUploadedFile("resume.docx", b"resume")
        skill = SimpleNamespace(id="skill-1")
        interest = SimpleNamespace(id="interest-1")

        @contextmanager
        def resume_context(_resume):
            yield "Resume text"

        with (
            patch.object(
                views.StudentProfile.objects, "filter"
            ) as profile_filter,
            patch(
                "accounts.ai_profile.resume_context",
                resume_context,
            ),
            patch(
                "accounts.ai_profile.build_profile_assistant",
                return_value=object(),
            ),
            patch(
                "agents.Runner.run_sync",
                return_value=SimpleNamespace(
                    final_output=json.dumps(
                        {
                            "skills": [
                                {"id": "skill-1", "level": 2},
                                {"id": "unknown", "level": 2},
                                {"id": "skill-1", "level": 9},
                            ],
                            "interests": [
                                "interest-1",
                                "unknown",
                            ],
                        }
                    )
                ),
            ),
            patch(
                "accounts.models.Skill.objects.all",
                return_value=[skill],
            ),
            patch(
                "accounts.models.Interest.objects.all",
                return_value=[interest],
            ),
        ):
            profile_filter.return_value.exists.return_value = True
            response = views.suggest_profile(
                self.make_request(resume)
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            json.loads(response.content),
            {
                "skills": [{"id": "skill-1", "level": 2}],
                "interests": ["interest-1"],
            },
        )


class ProjectDetailSkillDisplayTests(TestCase):
    def test_project_detail_displays_core_and_supporting_skills(self):
        visitor = User.objects.create_user(username="visitor")
        StudentProfile.objects.create(user=visitor)

        creator = User.objects.create_user(username="creator")

        project = Project.objects.create(
            title="Design Collaboration App",
            description="A mock project.",
            creator=creator,
        )

        figma = Skill.objects.create(name="Figma")
        css = Skill.objects.create(name="CSS")

        ProjectSkillRequirement.objects.create(
            project=project,
            skill=figma,
            min_level=2,
            is_core=True,
        )

        ProjectSkillRequirement.objects.create(
            project=project,
            skill=css,
            min_level=3,
            is_core=False,
        )

        self.client.force_login(visitor)

        response = self.client.get(
            f"/projects/{project.pk}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Core Skills")
        self.assertContains(response, "Figma")
        self.assertContains(response, "Supporting Skills")
        self.assertContains(response, "CSS")
        self.assertContains(response, "Intermediate")
        self.assertContains(response, "Advanced")


class ProjectRequirementLevelTests(TestCase):
    def setUp(self):
        self.creator = User.objects.create_user(
            username="creator"
        )

        self.member = User.objects.create_user(
            username="member"
        )

        self.outsider = User.objects.create_user(
            username="outsider"
        )

        StudentProfile.objects.create(user=self.creator)
        StudentProfile.objects.create(user=self.member)

        self.project = Project.objects.create(
            title="Design Project",
            description="Project description",
            creator=self.creator,
        )

        self.figma = Skill.objects.create(name="Figma")
        self.css = Skill.objects.create(name="CSS")

    def test_project_form_saves_minimum_skill_levels(self):
        form = ProjectForm(
            data={
                "title": "Design Project",
                "description": "Project description",
                "max_members": 4,
                f"core_skill_{self.figma.pk}": "on",
                f"core_level_{self.figma.pk}": "3",
                f"supporting_skill_{self.css.pk}": "on",
                f"supporting_level_{self.css.pk}": "2",
            },
            user=self.creator,
        )

        self.assertTrue(form.is_valid(), form.errors)

        project = form.save(commit=False)
        project.creator = self.creator
        project.save()

        form.save_m2m()
        form.save_requirements(project)

        requirements = {
            requirement.skill.name: requirement
            for requirement in project.skill_requirements.all()
        }

        self.assertEqual(requirements["Figma"].min_level, 3)
        self.assertTrue(requirements["Figma"].is_core)

        self.assertEqual(requirements["CSS"].min_level, 2)
        self.assertFalse(requirements["CSS"].is_core)

    def test_creator_can_edit_project_and_skill_levels(self):
        ProjectApplication.objects.create(
            project=self.project,
            applicant=self.member,
            status="accepted",
        )

        self.client.force_login(self.creator)

        response = self.client.post(
            f"/projects/{self.project.pk}/edit/",
            {
                "title": "Updated Design Project",
                "description": "Updated description",
                "max_members": 5,
                f"core_skill_{self.figma.pk}": "on",
                f"core_level_{self.figma.pk}": "3",
                f"supporting_skill_{self.css.pk}": "on",
                f"supporting_level_{self.css.pk}": "2",
            },
        )

        self.assertEqual(response.status_code, 302)

        self.project.refresh_from_db()

        self.assertEqual(
            self.project.title,
            "Updated Design Project",
        )

        self.assertEqual(
            self.project.description,
            "Updated description",
        )

        self.assertEqual(self.project.max_members, 5)

        core_requirement = self.project.skill_requirements.get(
            skill=self.figma
        )

        supporting_requirement = (
            self.project.skill_requirements.get(
                skill=self.css
            )
        )

        self.assertEqual(core_requirement.min_level, 3)
        self.assertTrue(core_requirement.is_core)

        self.assertEqual(supporting_requirement.min_level, 2)
        self.assertFalse(supporting_requirement.is_core)

    def test_accepted_member_cannot_edit_project(self):
        ProjectApplication.objects.create(
            project=self.project,
            applicant=self.member,
            status="accepted",
        )

        self.client.force_login(self.member)

        edit_url = f"/projects/{self.project.pk}/edit/"

        response = self.client.get(edit_url)
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            edit_url,
            {
                "title": "Unauthorized Project Update",
                "description": "Unauthorized description",
                "max_members": 5,
                f"core_skill_{self.figma.pk}": "on",
                f"core_level_{self.figma.pk}": "3",
            },
        )

        self.assertEqual(response.status_code, 403)

        self.project.refresh_from_db()

        self.assertEqual(
            self.project.title,
            "Design Project",
        )

        self.assertEqual(
            self.project.description,
            "Project description",
        )

        self.assertFalse(
            self.project.skill_requirements.exists()
        )

    def test_nonmember_cannot_edit_project(self):
        self.client.force_login(self.outsider)

        edit_url = f"/projects/{self.project.pk}/edit/"

        response = self.client.get(edit_url)
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            edit_url,
            {
                "title": "Unauthorized Project Update",
                "description": "Unauthorized description",
                "max_members": 5,
            },
        )

        self.assertEqual(response.status_code, 403)

        self.project.refresh_from_db()

        self.assertEqual(
            self.project.title,
            "Design Project",
        )

        self.assertEqual(
            self.project.description,
            "Project description",
        )

    def test_create_form_renders_interest_and_skill_choices(self):
        interest = Interest.objects.create(name="AI")

        self.client.force_login(self.creator)

        response = self.client.get("/projects/create/")

        self.assertEqual(response.status_code, 200)

        # Check the redesigned dropdown interface.
        self.assertContains(response, 'class="cp-option"')
        self.assertContains(response, 'data-category="interests"')
        self.assertContains(response, 'data-category="core"')
        self.assertContains(response, 'data-category="supporting"')

        # Check project interests.
        self.assertContains(response, "Project Interests")
        self.assertContains(response, 'name="interests"')
        self.assertContains(response, f'value="{interest.pk}"')
        self.assertContains(response, "AI")

        # Check core and supporting skill choices.
        self.assertContains(response, "Core Skills")
        self.assertContains(response, "Supporting Skills")
        self.assertContains(response, "Figma")
        self.assertContains(response, "CSS")

        # Check that skill selections and levels are rendered.
        for skill in (self.figma, self.css):
            self.assertContains(
                response,
                f'name="core_skill_{skill.pk}"',
            )

            self.assertContains(
                response,
                f'name="core_level_{skill.pk}"',
            )

            self.assertContains(
                response,
                f'name="supporting_skill_{skill.pk}"',
            )

            self.assertContains(
                response,
                f'name="supporting_level_{skill.pk}"',
            )

        self.assertContains(response, "Beginner")
        self.assertContains(response, "Intermediate")
        self.assertContains(response, "Advanced")
