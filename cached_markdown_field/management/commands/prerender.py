"""Command which renders the Markdown of CachedMarkdownFields again."""

from django.apps import apps
from django.core.management import BaseCommand, CommandError

from cached_markdown_field.models import cached_markdown_fields, prerender


class Command(BaseCommand):
    """Renders the stored Markdown again, e.g. after the compiler changed."""

    help = "Renders the Markdown of every CachedMarkdownField again and stores the HTML that changed."

    def add_arguments(self, parser):
        parser.add_argument("models", nargs="*", metavar="app_label.Model", help="Models to render; all by default")

    def handle(self, *args, models, **options):
        if models:
            try:
                selected = [apps.get_model(label) for label in models]
            except (LookupError, ValueError) as error:
                raise CommandError(error) from error
        else:
            selected = [model for model in apps.get_models() if cached_markdown_fields(model)]

        for model in selected:
            if not cached_markdown_fields(model):
                raise CommandError(f"{model._meta.label} has no CachedMarkdownField")
            changed = prerender(model._base_manager.all())
            self.stdout.write(f"{model._meta.label}: {changed} changed")
