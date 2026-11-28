"""The fields the CachedMarkdownField adds to the model and the form."""

import pytest

from cached_markdown_field.models import CachedMarkdownField
from test_app.forms import BracketedForm, DescriptionForm
from test_app.models import NameAndDescription, VerboseNameAndHelpDescription


def test_fields_exists():
    get_field = NameAndDescription._meta.get_field
    get_field("name")
    get_field("description_markdown")
    get_field("description_cached")


def test_verbose_name_and_help_text():
    markdown = VerboseNameAndHelpDescription._meta.get_field("description_markdown")
    assert markdown.verbose_name == "Description"
    assert markdown.help_text == "This should help you"


def test_form_shows_only_markdown():
    form = DescriptionForm()
    assert "description_markdown" in form.fields
    assert "description_cached" not in form.fields


@pytest.mark.django_db
def test_form_create():
    model = DescriptionForm({"description_markdown": "dummy"}).save()
    assert model.description == "<p>dummy</p>"


@pytest.mark.django_db
def test_form_update():
    existing = VerboseNameAndHelpDescription.objects.create(description="test")
    model = DescriptionForm(instance=existing, data={"description_markdown": "dummy_test"}).save()
    assert model.description == "<p>dummy_test</p>"
    assert existing.description == "<p>dummy_test</p>"


def test_form_without_commit_renders():
    """The HTML is ready before the row is saved."""
    model = DescriptionForm({"description_markdown": "dummy"}).save(commit=False)
    assert model.description == "<p>dummy</p>"


@pytest.mark.django_db
def test_form_field_name_with_underscore():
    model = BracketedForm({"long_description_markdown": "x"}).save()
    assert model.long_description == "[x]"
    assert model.long_description_markdown == "x"


def test_compiler_dotted_path():
    assert CachedMarkdownField(compiler="test_app.markdown.brackets").render("x") == "[x]"


def test_compiler_follows_markdownx(monkeypatch):
    """By default the field renders like the markdownx editor preview."""
    monkeypatch.setattr("markdownx.settings.MARKDOWNX_MARKDOWNIFY_FUNCTION", "test_app.markdown.brackets")
    assert CachedMarkdownField().render("x") == "[x]"


def test_compiler_default():
    assert CachedMarkdownField().render("*x*") == "<p><em>x</em></p>"


def test_render_none():
    assert CachedMarkdownField().render(None) is None
