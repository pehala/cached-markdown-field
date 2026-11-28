from django.forms import ModelForm

from test_app.models import Article, Bracketed


class ArticleForm(ModelForm):
    class Meta:
        model = Article
        fields = "__all__"


class BracketedForm(ModelForm):
    class Meta:
        model = Bracketed
        fields = "__all__"
