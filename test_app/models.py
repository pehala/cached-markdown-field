from django.db import models
from django.db.models import CharField

from cached_markdown_field.models import CachedMarkdownField


class Article(models.Model):
    name = CharField(max_length=20, blank=True)
    description = CachedMarkdownField(verbose_name="Description", help_text="This should help you")


class Bracketed(models.Model):
    """Rendered by a compiler given by its dotted path, which shows a second rendering."""

    long_description = CachedMarkdownField(compiler="test_app.markdown.brackets")


class Song(models.Model):
    """HTML column with a name of its own."""

    text = CachedMarkdownField(cache_field="prerendered", compiler="test_app.markdown.brackets")


class Described(models.Model):
    description = CachedMarkdownField(compiler="test_app.markdown.brackets")

    class Meta:
        abstract = True


class Child(Described):
    name = CharField(max_length=20, blank=True)


class Plain(models.Model):
    """Has no CachedMarkdownField."""

    name = CharField(max_length=20)


class Nullable(models.Model):
    """Markdown which may be missing."""

    text = CachedMarkdownField(null=True, compiler="test_app.markdown.brackets")


class SongProxy(Song):
    """Shares the table, and the HTML column, of Song."""

    class Meta:
        proxy = True


class Lyrics(Song):
    """Multi-table child: the HTML column of Song plus one of its own."""

    notes = CachedMarkdownField(compiler="test_app.markdown.brackets")
