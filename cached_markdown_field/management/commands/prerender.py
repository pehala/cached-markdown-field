"""Command which prerenders the Markdown of CachedMarkdownFields."""

from django.apps import apps
from django.core.management import BaseCommand, CommandError

from cached_markdown_field.models import cached_markdown_fields
from cached_markdown_field.prerender import iter_prerender


def own_fields(model) -> list[str]:
    """Names of the CachedMarkdownFields ``model`` declares itself, not the ones it inherits (proxy, multi-table)."""
    return [field.name for field in cached_markdown_fields(model) if field.model is model]


class Command(BaseCommand):
    """Renders the stored Markdown again, e.g. after the compiler changed."""

    help = "Renders the Markdown of every CachedMarkdownField again and stores the HTML that changed."

    def add_arguments(self, parser):
        parser.add_argument("models", nargs="*", metavar="app_label.Model", help="Models to render; all by default")
        parser.add_argument("--batch-size", type=int, default=None, help="Rows stored per query")

    def handle(self, *args, models, batch_size, **options):
        if batch_size is not None and batch_size < 1:
            raise CommandError("--batch-size must be positive")
        if models:
            try:
                selected = [apps.get_model(label) for label in models]
            except (LookupError, ValueError) as error:
                raise CommandError(error) from error
            for model in selected:
                if not cached_markdown_fields(model):
                    raise CommandError(f"{model._meta.label} has no CachedMarkdownField")
            targets = [(model, None) for model in selected]
        else:
            # The model of an inherited field renders it, so a proxy or multi-table child must not do it again
            targets = [(model, own_fields(model)) for model in apps.get_models() if own_fields(model)]

        for model, fields in targets:
            rows = iter_prerender(model._base_manager.all(), fields=fields, batch_size=batch_size)
            changed = sum(1 for _ in rows)
            self.stdout.write(f"{model._meta.label}: {changed} changed")
