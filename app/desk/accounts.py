from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.db import transaction

from .models import Firm, Membership


class SignupForm(UserCreationForm):
    firm_name = forms.CharField(label="Practice name", max_length=100, min_length=2,
                                widget=forms.TextInput(attrs={"autocomplete": "organization"}))
    username = forms.RegexField(
        regex=r"^[a-zA-Z0-9_.-]{3,40}$", label="Username", max_length=40,
        error_messages={"invalid": "Use 3–40 letters, numbers, dots, hyphens or underscores."},
        widget=forms.TextInput(attrs={"autocomplete": "username", "autocapitalize": "none"}),
    )
    field_order = ["firm_name", "username", "password1", "password2"]

    def clean_username(self):
        name = self.cleaned_data["username"].lower()
        if User.objects.filter(username=name).exists():
            raise forms.ValidationError("Choose another username.")
        return name

    @transaction.atomic
    def create_practice(self):
        user = self.save()
        firm = Firm.objects.create(name=self.cleaned_data["firm_name"])
        Membership.objects.create(user=user, firm=firm, role=Membership.Role.OWNER)
        return user


class SignInForm(AuthenticationForm):
    def clean_username(self):
        return self.cleaned_data["username"].lower()
