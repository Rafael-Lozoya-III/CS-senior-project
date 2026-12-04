from django import forms
from boards.models import Class
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import (
    CalendarEvent,
    Interest,
    Project,
    ProjectSkillRequirement,
    Skill,
    StudentProfile,
)


class StudentProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)

    interests = forms.ModelMultipleChoiceField(
        queryset=Interest.objects.all().order_by("name"),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = StudentProfile
        fields = ["grade_level", "experience", "interests"]
        labels = {
            "experience": "About Me",
        }
        widgets = {
            "experience": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "Tell others about yourself...",
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user")
        super().__init__(*args, **kwargs)

        self.user = user
        self.fields["first_name"].initial = user.first_name
        self.fields["last_name"].initial = user.last_name

        self.skill_fields = []

        for skill in Skill.objects.all().order_by("name"):
            field_name = f"skill_{skill.id}"

            self.fields[field_name] = forms.TypedChoiceField(
                label=skill.name,
                choices=[
                    ("", "Not selected"),
                    (1, "Beginner"),
                    (2, "Intermediate"),
                    (3, "Advanced"),
                ],
                coerce=int,
                empty_value=None,
                required=False,
            )

            self.skill_fields.append(self[field_name])

            if self.instance.pk:
                student_skill = self.instance.studentskill_set.filter(
                    skill=skill
                ).first()

                if student_skill:
                    self.fields[field_name].initial = student_skill.level

    def save(self, commit=True):
        profile = super().save(commit=False)

        if not commit:
            return profile

        self.user.first_name = self.cleaned_data["first_name"]
        self.user.last_name = self.cleaned_data["last_name"]
        self.user.save()

        profile.save()
        profile.interests.set(self.cleaned_data["interests"])

        for skill in Skill.objects.all():
            field_name = f"skill_{skill.id}"
            level = self.cleaned_data.get(field_name)

            if level is None:
                profile.studentskill_set.filter(skill=skill).delete()
            else:
                profile.studentskill_set.update_or_create(
                    skill=skill,
                    defaults={"level": level},
                )

        return profile


class StudentSignUpForm(UserCreationForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField(required=True)
    grade_level = forms.ChoiceField(
        choices=StudentProfile.GRADE_LEVELS
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "grade_level",
            "password1",
            "password2",
        ]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if not email.endswith("@utrgv.edu"):
            raise forms.ValidationError(
                    "Please use your UTRGV school email."
            )
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists."
            )
        return email

    def save(self, commit=True):
        user = super().save(commit=False)

        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]

        if commit:
            user.save()

            StudentProfile.objects.create(
                user=user,
                grade_level=self.cleaned_data["grade_level"],
            )

        return user

class ClassForm(forms.ModelForm):
    class Meta:
        model = Class
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(attrs={
                "placeholder": "Example: CS 4390 - Senior Project",
            }),
            "description": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Describe your class...",
            }),
        }

class ProjectForm(forms.ModelForm):
    core_skills = forms.ModelMultipleChoiceField(
        queryset=Skill.objects.all().order_by("name"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Skills every teammate should have.",
    )
    supporting_skills = forms.ModelMultipleChoiceField(
        queryset=Skill.objects.all().order_by("name"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Additional skills that would help the project.",
    )

    class Meta:
        model = Project
        fields = [
            "title",
            "description",
            "interests",
            "class_group",
            "max_members",
        ]

        labels = {
            "title": "Project Title",
            "description": "Description",
            "interests": "Project Interests",
            "class_group": "Class (Optional)",
            "max_members": "Maximum Team Members",
        }

        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "interests": forms.CheckboxSelectMultiple(),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["class_group"].queryset = (
            Class.objects.filter(members=user)
            if user is not None and user.is_authenticated
            else Class.objects.none()
        )

        self.fields["class_group"].empty_label = (
            "Independent Project (No Class)"
        )

        self.fields["max_members"].min_value = 2
        self.fields["max_members"].max_value = 10
        self.fields["max_members"].widget.attrs.update({
            "min": 2,
            "max": 10,
        })

    def clean(self):
        cleaned_data = super().clean()
        core_skills = cleaned_data.get("core_skills", [])
        supporting_skills = cleaned_data.get("supporting_skills", [])

        if set(core_skills) & set(supporting_skills):
            self.add_error(
                "supporting_skills",
                "A skill cannot be both core and supporting.",
            )

        return cleaned_data

    def save_requirements(self, project):
        requirements = [
            ProjectSkillRequirement(
                project=project,
                skill=skill,
                is_core=True,
            )
            for skill in self.cleaned_data["core_skills"]
        ]

        requirements.extend(
            ProjectSkillRequirement(
                project=project,
                skill=skill,
                is_core=False,
            )
            for skill in self.cleaned_data["supporting_skills"]
        )

        ProjectSkillRequirement.objects.bulk_create(requirements)


class CalendarEventForm(forms.ModelForm):
    class Meta:
        model = CalendarEvent
        fields = ["title", "date", "description"]

        labels = {
            "title": "Event Title",
            "date": "Date",
            "description": "Description (Optional)",
        }

        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "e.g. Project meeting"}
            ),
            "date": forms.DateInput(
                attrs={"type": "date"}
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Add any important details..."
                }
            ),
        }

    def clean_date(self):
        event_date = self.cleaned_data["date"]

        if event_date < timezone.localdate():
            raise ValidationError(
                "Events cannot be scheduled in the past."
            )

        return event_date
