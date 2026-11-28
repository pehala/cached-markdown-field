from django.forms import ModelForm

from test_app.models import Bracketed, VerboseNameAndHelpDescription


class DescriptionForm(ModelForm):
    class Meta:
        model = VerboseNameAndHelpDescription
        fields = "__all__"


class BracketedForm(ModelForm):
    class Meta:
        model = Bracketed
        fields = "__all__"
