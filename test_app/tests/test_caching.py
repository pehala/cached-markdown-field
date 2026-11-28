"""When the HTML is rendered and stored."""

import warnings

import pytest
from django.apps import apps
from django.db.migrations.state import ProjectState
from django.db.models import F

from test_app.models import Article, Bracketed, Lyrics, Nullable, Song, SongProxy


def test_markdown_is_the_field():
    article = Article(description="*x*")
    assert article.description == "*x*"
    assert article.description_html == "<p><em>x</em></p>"


@pytest.mark.django_db
def test_loading_does_not_render(calls):
    song = Song.objects.create(text="text")
    calls.clear()
    assert Song.objects.get(pk=song.pk).text_html == "[text]"
    assert calls == []


@pytest.mark.django_db
def test_assignment_renders(calls):
    song = Song.objects.create(text="old")
    song.text = "new"
    assert song.prerendered == "[new]"
    song.save()
    assert calls == ["old", "new"]
    assert Song.objects.get(pk=song.pk).prerendered == "[new]"


@pytest.mark.django_db
def test_save_renders_again(calls):
    """A full save renders the stored Markdown again, so a changed compiler is picked up."""
    song = Song.objects.create(text="text")
    song = Song.objects.get(pk=song.pk)
    calls.clear()
    song.save()
    assert calls == ["text"]


@pytest.mark.django_db
def test_save_with_update_fields(calls):
    song = Song.objects.create(text="old")
    calls.clear()
    song.text = "new"
    song.save(update_fields=["text", "prerendered"])
    assert Song.objects.get(pk=song.pk).prerendered == "[new]"
    assert calls == ["new"]


@pytest.mark.django_db
def test_create_renders_once(calls):
    Song.objects.create(text="text")
    assert calls == ["text"]


def test_runtime_cache_renders_once(uncached, calls):
    assert uncached.text_html == "[text]"
    assert uncached.text_html == "[text]"
    assert calls == ["text"]
    assert Song.objects.get(pk=uncached.pk).prerendered == "[text]"


def test_runtime_cache_stores_only_the_cache(uncached):
    """Saving the whole model would also store a stale value of every other field."""
    Song.objects.filter(pk=uncached.pk).update(text="changed elsewhere", prerendered="[changed elsewhere]")
    assert uncached.text_html == "[text]"
    row = Song.objects.get(pk=uncached.pk)
    assert (row.text, row.prerendered) == ("changed elsewhere", "[changed elsewhere]")


def test_runtime_cache_does_not_store_html_of_other_markdown(uncached):
    """The row changed since it was read: its HTML stays missing instead of holding another text's rendering."""
    Song.objects.filter(pk=uncached.pk).update(text="changed elsewhere")
    assert uncached.text_html == "[text]"
    row = Song.objects.get(pk=uncached.pk)
    assert (row.text, row.prerendered) == ("changed elsewhere", None)


@pytest.mark.django_db(databases=["default", "other"])
def test_runtime_cache_follows_the_database():
    song = Song.objects.using("other").create(text="text")
    Song.objects.using("other").filter(pk=song.pk).update(prerendered=None)
    assert Song.objects.using("other").get(pk=song.pk).text_html == "[text]"
    assert Song.objects.using("other").get(pk=song.pk).prerendered == "[text]"
    assert not Song.objects.exists()


@pytest.mark.django_db
def test_null_markdown_is_nothing_missing(django_assert_num_queries, no_runtime_cache):
    nullable = Nullable.objects.create(text=None)
    nullable = Nullable.objects.get(pk=nullable.pk)
    with django_assert_num_queries(0):
        assert nullable.text_html is None
        assert nullable.text_html is None


def test_runtime_cache_does_not_insert():
    bracketed = Bracketed(long_description="text")
    assert bracketed.long_description_html == "[text]"
    assert bracketed.pk is None


def test_runtime_cache_disabled(no_runtime_cache, uncached):
    with pytest.raises(ValueError, match="test_app.Song.text"):
        uncached.text_html  # noqa: B018


@pytest.mark.django_db
def test_empty_html_counts_as_cached():
    """Only a missing HTML is rendered, an empty one is used as it is."""
    song = Song.objects.create(text="")
    Song.objects.filter(pk=song.pk).update(prerendered="")
    assert Song.objects.get(pk=song.pk).text_html == ""


@pytest.mark.django_db
def test_no_cache(no_cache, calls):
    song = Song.objects.create(text="test", prerendered="dummy")
    assert calls == []
    assert song.text_html == "[test]"
    song.text = "other"
    song.save()
    assert calls == ["test"]
    assert Song.objects.get(pk=song.pk).prerendered == "dummy"


@pytest.mark.django_db
def test_second_save_does_not_render(calls):
    """The HTML is rendered again by the first save of an instance, not by every save of it."""
    song = Song.objects.get(pk=Song.objects.create(text="text").pk)
    calls.clear()
    song.save()
    song.save()
    assert calls == ["text"]
    song.text = "other"
    song.save()
    assert calls == ["text", "other"]


@pytest.mark.django_db
def test_bulk_create_renders(calls):
    Song.objects.bulk_create([Song(text="a"), Song(text="b")])
    assert calls == ["a", "b"]
    assert sorted(Song.objects.values_list("prerendered", flat=True)) == ["[a]", "[b]"]


@pytest.mark.django_db
def test_deferred_fields(calls):
    song = Song.objects.create(text="text")
    calls.clear()
    assert Song.objects.defer("prerendered").get(pk=song.pk).text_html == "[text]"
    assert Song.objects.only("id", "prerendered").get(pk=song.pk).text_html == "[text]"
    assert calls == []


@pytest.mark.django_db
def test_refresh_does_not_render(calls):
    song = Song.objects.create(text="old")
    Song.objects.filter(pk=song.pk).update(text="new", prerendered="[new]")
    calls.clear()
    song.refresh_from_db()
    assert calls == []
    assert (song.text, song.prerendered) == ("new", "[new]")


@pytest.mark.django_db
def test_refresh_of_the_markdown_renders(calls):
    """The HTML is not read, so it is rendered from the Markdown which was."""
    song = Song.objects.create(text="old")
    Song.objects.filter(pk=song.pk).update(text="new")
    song.refresh_from_db(fields=["text"])
    assert song.prerendered == "[new]"


@pytest.mark.django_db
def test_expression_is_not_rendered(calls):
    song = Song.objects.create(text="old")
    calls.clear()
    song.text = F("text")
    assert calls == []
    assert song.prerendered is None
    with pytest.raises(ValueError, match="refresh_from_db"):
        song.text_html  # noqa: B018
    song.save()
    # The HTML of an expression is not known before it is read back, so the row has none yet
    assert Song.objects.get(pk=song.pk).prerendered is None
    song.refresh_from_db()
    assert song.text_html == "[old]"
    assert Song.objects.get(pk=song.pk).prerendered == "[old]"


@pytest.mark.django_db
def test_update_fields_without_html_warns(calls):
    song = Song.objects.create(text="old")
    song.text = "new"
    with pytest.warns(RuntimeWarning, match="add 'prerendered' to update_fields"):
        song.save(update_fields=["text"])


@pytest.mark.django_db
def test_only_without_html_warns(calls):
    """Django narrows update_fields to the loaded fields, which leaves the HTML out."""
    song = Song.objects.only("id").get(pk=Song.objects.create(text="old").pk)
    song.text = "new"
    with pytest.warns(RuntimeWarning, match="prerendered"):
        song.save()


@pytest.mark.django_db
def test_update_fields_with_html_or_without_markdown_is_quiet(calls):
    song = Song.objects.create(text="old")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        song.save(update_fields=["text", "prerendered"])
        song.save(update_fields=["prerendered"])
        song.save()


@pytest.mark.django_db
def test_proxy_model(calls):
    song = SongProxy.objects.create(text="text")
    assert song.prerendered == "[text]"
    assert Song.objects.get(pk=song.pk).prerendered == "[text]"
    assert calls == ["text"]


@pytest.mark.django_db
def test_multi_table_model(calls):
    lyrics = Lyrics.objects.create(text="a", notes="b")
    assert calls == ["a", "b"]
    lyrics = Lyrics.objects.get(pk=lyrics.pk)
    assert (lyrics.text_html, lyrics.notes_html) == ("[a]", "[b]")
    assert Song.objects.get(pk=lyrics.pk).prerendered == "[a]"
    Lyrics.objects.filter(pk=lyrics.pk).update(notes_cached=None)
    assert Lyrics.objects.get(pk=lyrics.pk).notes_html == "[b]"
    assert Lyrics.objects.get(pk=lyrics.pk).notes_cached == "[b]"


def test_historical_model_does_not_render(calls):
    """A model built from migrations may lack the HTML column, so it is left alone."""
    historical = ProjectState.from_apps(apps).apps.get_model("test_app.Song")
    song = historical(text="old")
    song.text = "new"
    assert calls == []
