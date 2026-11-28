import pytest

from test_app.models import Song


@pytest.fixture
def no_cache(settings):
    """Caching is off."""
    settings.MARKDOWN_CACHE = False


@pytest.fixture
def no_runtime_cache(settings):
    """A missing cache is an error."""
    settings.MARKDOWN_CACHE_RUNTIME = False


@pytest.fixture
def calls(monkeypatch):
    """The texts the compiler of Bracketed, Song and the models built on it rendered."""
    rendered = []
    monkeypatch.setattr("test_app.markdown.brackets", lambda text: rendered.append(text) or f"[{text}]")
    return rendered


@pytest.fixture
def uncached(db):
    """A stored row whose HTML is missing."""
    song = Song.objects.create(text="text")
    Song.objects.filter(pk=song.pk).update(prerendered=None)
    return Song.objects.get(pk=song.pk)
