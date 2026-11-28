"""Prerendering stored rows."""

import pytest
from django.core.management import CommandError, call_command

from cached_markdown_field.prerender import iter_prerender, prerender
from test_app.models import Article, Lyrics, Song


@pytest.fixture
def stale(db):
    """A row whose stored HTML is out of date, next to one whose HTML is current."""
    stale = Song.objects.create(text="stale")
    Song.objects.filter(pk=stale.pk).update(prerendered="old")
    Song.objects.create(text="current")
    return stale


def test_prerender(stale):
    changed = prerender(Song.objects.all())
    assert [song.pk for song in changed] == [stale.pk]
    assert Song.objects.get(pk=stale.pk).prerendered == "[stale]"


def test_prerender_unknown_field(stale):
    with pytest.raises(ValueError, match="test_app.Song has no CachedMarkdownField named missing"):
        prerender(Song.objects.all(), fields=["missing"])
    with pytest.raises(ValueError, match="missing"):
        iter_prerender(Song.objects.all(), fields=["missing"])
    assert Song.objects.get(pk=stale.pk).prerendered == "old"


def test_prerender_selected_field(db, calls):
    lyrics = Lyrics.objects.create(text="a", notes="b")
    Lyrics.objects.filter(pk=lyrics.pk).update(prerendered="old", notes_cached="old")
    assert len(prerender(Lyrics.objects.all(), fields=["notes"])) == 1
    row = Lyrics.objects.get(pk=lyrics.pk)
    assert (row.prerendered, row.notes_cached) == ("old", "[b]")


@pytest.mark.parametrize("batch_size", [None, 1, 2, 5])
def test_prerender_in_batches(db, batch_size):
    for number in range(5):
        Song.objects.create(text=str(number))
    Song.objects.update(prerendered="old")
    assert len(prerender(Song.objects.all(), batch_size=batch_size)) == 5
    assert set(Song.objects.values_list("prerendered", flat=True)) == {f"[{number}]" for number in range(5)}


@pytest.mark.django_db(databases=["default", "other"])
def test_prerender_follows_the_queryset_database():
    song = Song.objects.using("other").create(text="a")
    Song.objects.using("other").update(prerendered="old")
    assert [row.pk for row in prerender(Song.objects.using("other").all())] == [song.pk]
    assert Song.objects.using("other").get(pk=song.pk).prerendered == "[a]"


def test_command(stale, capsys):
    Article.objects.create(description="a")
    call_command("prerender")
    assert Song.objects.get(pk=stale.pk).prerendered == "[stale]"
    output = capsys.readouterr().out
    assert "test_app.Song: 1 changed" in output
    assert "test_app.Article: 0 changed" in output


def test_command_renders_inherited_fields_once(db, calls, capsys):
    """Proxy and multi-table models share the fields, and the rows, of their parent."""
    Lyrics.objects.create(text="a", notes="b")
    calls.clear()
    call_command("prerender")
    assert sorted(calls) == ["a", "b"]
    output = capsys.readouterr().out
    assert "test_app.SongProxy" not in output
    assert "test_app.Song: " in output
    assert "test_app.Lyrics: " in output


def test_command_batch_size(stale, capsys):
    call_command("prerender", "test_app.Song", batch_size=1)
    assert Song.objects.get(pk=stale.pk).prerendered == "[stale]"
    assert "test_app.Song: 1 changed" in capsys.readouterr().out


def test_command_wrong_batch_size(db):
    with pytest.raises(CommandError, match="positive"):
        call_command("prerender", batch_size=0)


def test_command_selected_model(stale):
    call_command("prerender", "test_app.Article")
    assert Song.objects.get(pk=stale.pk).prerendered == "old"


@pytest.mark.parametrize("label", ["test_app.Plain", "test_app.Missing", "nonsense"])
def test_command_wrong_model(db, label):
    with pytest.raises(CommandError):
        call_command("prerender", label)
