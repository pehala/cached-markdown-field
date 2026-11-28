"""The columns, forms and migrations of a CachedMarkdownField."""

import pytest
from django.apps import apps
from django.db import migrations, models
from django.db.migrations.state import ModelState, ProjectState
from django.test.utils import isolate_apps
from markdownx.models import MarkdownxField
from markdownx.widgets import MarkdownxWidget

from cached_markdown_field.models import CachedMarkdownField, HiddenTextField
from test_app.forms import ArticleForm, BracketedForm
from test_app.models import Article, Bracketed, Child, Song


def field_names(model):
    return [field.name for field in model._meta.concrete_fields]


def test_columns():
    assert field_names(Article) == ["id", "name", "description", "description_cached"]
    assert isinstance(Article._meta.get_field("description_cached"), HiddenTextField)


def test_cache_field_name():
    assert field_names(Song) == ["id", "text", "prerendered"]


def test_abstract_parent():
    """A child of an abstract model gets the HTML column once."""
    assert field_names(Child) == ["id", "description", "name", "description_cached"]
    assert Child(description="x").description_html == "[x]"


def test_verbose_name_and_help_text():
    markdown = Article._meta.get_field("description")
    assert markdown.verbose_name == "Description"
    assert markdown.help_text == "This should help you"


def test_form_shows_only_markdown():
    form = ArticleForm()
    assert list(form.fields) == ["name", "description"]
    assert isinstance(form.fields["description"].widget, MarkdownxWidget)


@pytest.mark.django_db
def test_form_create():
    article = ArticleForm({"description": "dummy"}).save()
    assert article.description == "dummy"
    assert article.description_html == "<p>dummy</p>"
    assert Article.objects.get(pk=article.pk).description_cached == "<p>dummy</p>"


@pytest.mark.django_db
def test_form_update():
    existing = Article.objects.create(description="test")
    article = ArticleForm(instance=existing, data={"description": "dummy_test"}).save()
    assert article.description_html == "<p>dummy_test</p>"
    assert Article.objects.get(pk=article.pk).description_html == "<p>dummy_test</p>"


@pytest.mark.django_db
def test_form_update_renders_once(monkeypatch):
    existing = Bracketed.objects.create(long_description="a")
    calls = []
    monkeypatch.setattr("test_app.markdown.brackets", lambda text: calls.append(text) or f"[{text}]")
    BracketedForm(instance=existing, data={"long_description": "b"}).save()
    assert calls == ["b"]


def test_form_without_commit_renders():
    """The HTML is ready before the row is saved."""
    article = ArticleForm(instance=Article(description="old"), data={"description": "new"}).save(commit=False)
    assert article.description_cached == "<p>new</p>"


def test_deconstruct():
    """The compiler is no part of the migrations."""
    _, _, _, kwargs = Song._meta.get_field("text").deconstruct()
    assert kwargs["cache_field"] == "prerendered"
    assert "compiler" not in kwargs
    _, _, _, kwargs = Article._meta.get_field("description").deconstruct()
    assert "cache_field" not in kwargs


@pytest.mark.parametrize("model", [Article, Song, Child])
def test_migration_state(model):
    """A model built from migrations has the HTML column the migrations list, and no other."""
    historical = ProjectState.from_apps(apps).apps.get_model(model._meta.label)
    assert historical.__module__ == "__fake__"
    assert field_names(historical) == field_names(model)


def test_upgrade_from_0_1():
    """After the documented rename of the Markdown column, the migrations only change the class of the field."""
    old = ProjectState()
    old.add_model(
        ModelState(
            "test_app",
            "Article",
            [
                ("id", models.AutoField(primary_key=True)),
                ("name", models.CharField(max_length=20, blank=True)),
                ("description_markdown", MarkdownxField(verbose_name="Description", help_text="This should help you")),
                ("description_cached", HiddenTextField(null=True)),
            ],
        )
    )
    rename = migrations.RenameField("article", "description_markdown", "description")
    rename.state_forwards("test_app", old)

    # Same columns, so the autodetector adds and removes nothing; only the class of the Markdown field differs
    current = ProjectState.from_apps(apps).models["test_app", "article"]
    renamed = old.models["test_app", "article"]
    assert sorted(renamed.fields) == sorted(current.fields)
    before = renamed.fields["description"].deconstruct()
    after = current.fields["description"].deconstruct()
    assert before[1] == "markdownx.models.MarkdownxField"
    assert after[1] == "cached_markdown_field.models.CachedMarkdownField"
    assert before[3] == after[3]
    assert renamed.fields["description_cached"].deconstruct() == current.fields["description_cached"].deconstruct()


@isolate_apps("test_app")
def test_check_field_clash():
    class Clash(models.Model):
        text = CachedMarkdownField(cache_field="prerendered")
        prerendered = models.TextField(null=True)

    # The model check is what manage.py check runs
    assert "cached_markdown_field.E001" in [error.id for error in Clash.check()]


@isolate_apps("test_app")
def test_check_html_clash():
    class Clash(models.Model):
        text = CachedMarkdownField()

        def text_html(self):
            return "mine"

    assert [error.id for error in Clash.check()] == ["cached_markdown_field.E002"]


@isolate_apps("test_app")
def test_check_ok():
    class Fine(models.Model):
        text = CachedMarkdownField()

    assert Fine.check() == []


@isolate_apps("test_app")
def test_check_inherited_html_is_not_a_clash():
    class Base(models.Model):
        text = CachedMarkdownField()

        class Meta:
            abstract = True

    class Fine(Base):
        pass

    assert Fine.check() == []


def test_compiler_dotted_path():
    assert CachedMarkdownField(compiler="test_app.markdown.brackets").render("x") == "[x]"


def test_compiler_callable():
    assert CachedMarkdownField(compiler=str.upper).render("x") == "X"


def test_compiler_follows_markdownx(monkeypatch):
    """By default the field renders like the markdownx editor preview, read on every rendering."""
    field = CachedMarkdownField()
    assert field.render("*x*") == "<p><em>x</em></p>"
    monkeypatch.setattr("markdownx.settings.MARKDOWNX_MARKDOWNIFY_FUNCTION", "test_app.markdown.brackets")
    assert field.render("x") == "[x]"


def test_render_none():
    assert CachedMarkdownField().render(None) is None
