"""When the HTML is rendered and stored."""

import pytest

from test_app.models import Bracketed, NameAndDescription


@pytest.fixture
def no_cache(settings):
    """Caching is off."""
    settings.MARKDOWN_CACHE = False


@pytest.fixture
def no_runtime_cache(settings):
    """A missing cache is an error."""
    settings.MARKDOWN_CACHE_RUNTIME = False


@pytest.fixture
def uncached(db):
    """A stored row whose cache is empty."""
    entity = Bracketed.objects.create(long_description="text")
    Bracketed.objects.filter(pk=entity.pk).update(long_description_cached=None)
    return Bracketed.objects.get(pk=entity.pk)


def test_assignment_renders():
    entity = NameAndDescription(description="*x*")
    assert entity.description_cached == "<p><em>x</em></p>"
    assert entity.description == "<p><em>x</em></p>"


def test_runtime_cache_renders_once(uncached):
    assert uncached.long_description == "[text]"
    assert Bracketed.objects.get(pk=uncached.pk).long_description_cached == "[text]"


def test_runtime_cache_stores_only_the_cache(uncached):
    uncached.long_description_markdown = "unsaved"
    assert uncached.long_description == "[unsaved]"
    assert Bracketed.objects.get(pk=uncached.pk).long_description_markdown == "text"


def test_runtime_cache_does_not_insert():
    entity = Bracketed(long_description_markdown="text")
    assert entity.long_description == "[text]"
    assert entity.pk is None


def test_runtime_cache_disabled(no_runtime_cache, uncached):
    with pytest.raises(ValueError):
        uncached.long_description  # noqa: B018


@pytest.mark.django_db
def test_empty_html_counts_as_cached():
    """Only a missing cache is rendered, an empty one is used as it is."""
    entity = Bracketed.objects.create(long_description="")
    Bracketed.objects.filter(pk=entity.pk).update(long_description_cached="")
    assert Bracketed.objects.get(pk=entity.pk).long_description == ""


@pytest.mark.django_db
def test_save_renders_direct_assignment():
    """The cache follows the Markdown however it was set."""
    entity = Bracketed.objects.create(long_description="old")
    entity.long_description_markdown = "new"
    entity.save()
    assert Bracketed.objects.get(pk=entity.pk).long_description == "[new]"


@pytest.mark.django_db
def test_create_with_markdown_column():
    entity = Bracketed.objects.create(long_description_markdown="text")
    assert Bracketed.objects.get(pk=entity.pk).long_description_cached == "[text]"


@pytest.mark.django_db
def test_no_cache(no_cache):
    entity = NameAndDescription(description_markdown="test", description_cached="dummy")
    assert entity.description == "<p>test</p>"
    entity.save()
    assert NameAndDescription.objects.get(pk=entity.pk).description_cached == "dummy"
