"""Rendering stored rows again."""

import pytest
from django.core.management import CommandError, call_command

from cached_markdown_field.models import prerender
from test_app.models import Bracketed, NameAndDescription


@pytest.fixture
def stale(db):
    """A row whose stored HTML is out of date and one whose HTML is current."""
    stale = Bracketed.objects.create(long_description="stale")
    Bracketed.objects.filter(pk=stale.pk).update(long_description_cached="old")
    Bracketed.objects.create(long_description="current")
    return stale


def test_prerender(stale):
    assert prerender(Bracketed.objects.all()) == 1
    assert Bracketed.objects.get(pk=stale.pk).long_description_cached == "[stale]"


def test_prerender_other_field(stale):
    assert prerender(Bracketed.objects.all(), fields=["missing"]) == 0
    assert Bracketed.objects.get(pk=stale.pk).long_description_cached == "old"


def test_command(stale, capsys):
    NameAndDescription.objects.create(name="a", description="a")
    call_command("prerender")
    assert Bracketed.objects.get(pk=stale.pk).long_description_cached == "[stale]"
    output = capsys.readouterr().out
    assert "test_app.Bracketed: 1 changed" in output
    assert "test_app.NameAndDescription: 0 changed" in output


def test_command_selected_model(stale, capsys):
    call_command("prerender", "test_app.NameAndDescription")
    assert Bracketed.objects.get(pk=stale.pk).long_description_cached == "old"


@pytest.mark.parametrize("label", ["test_app.Plain", "test_app.Missing", "nonsense"])
def test_command_wrong_model(db, label):
    with pytest.raises(CommandError):
        call_command("prerender", label)
