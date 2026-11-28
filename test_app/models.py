from django.db import models
from django.db.models import CharField

from cached_markdown_field.models import CachedMarkdownField


class NameAndDescription(models.Model):
    name = CharField(max_length=20)
    description = CachedMarkdownField()


class VerboseNameAndHelpDescription(models.Model):
    description = CachedMarkdownField(verbose_name="Description", help_text="This should help you")


class Bracketed(models.Model):
    """Rendered by a compiler given by its dotted path."""

    long_description = CachedMarkdownField(compiler="test_app.markdown.brackets")


class Plain(models.Model):
    """Has no CachedMarkdownField."""

    name = CharField(max_length=20)
