"""Markdown model field that stores the rendered HTML in a column of its own."""

import functools
import warnings
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.core import checks
from django.db.models import Model, TextField
from django.db.models.query_utils import DeferredAttribute
from django.db.models.signals import pre_save
from django.utils.module_loading import import_string
from markdownx.models import MarkdownxField

MarkdownCompiler = Callable[[str], str]

# Module of the models Django builds from migrations; they list the cache column themselves
HISTORICAL_MODULE = "__fake__"

# Set on an instance while refresh_from_db() reloads all of its fields, which load the HTML as well
REFRESHING = "_cached_markdown_refreshing"


def get_setting(key: str, default: bool) -> bool:
    """The Django setting ``key`` as a bool, or ``default`` when it is not set."""
    return bool(getattr(settings, key, default))


def is_expression(value: Any) -> bool:
    """Whether ``value`` is a query expression such as ``F("text")``, which the database evaluates."""
    return hasattr(value, "resolve_expression")


class HtmlProperty(property):
    """The ``<name>_html`` attribute, told apart from an attribute of the same name the model defined itself."""


class HiddenTextField(TextField):
    """Column with the rendered HTML; left out of forms, rendered again whenever the row is saved with it."""

    source: "CachedMarkdownField | None" = None

    def formfield(self, **kwargs):
        return None

    def pre_save(self, model_instance, add):
        if self.source is not None and get_setting("MARKDOWN_CACHE", True):
            self.source.cache(model_instance, force=False)
        return super().pre_save(model_instance, add)


class MarkdownDescriptor(DeferredAttribute):
    """Renders the HTML as soon as the Markdown of a loaded or created instance changes."""

    def __set__(self, instance, value):
        data = instance.__dict__
        attname = self.field.attname
        changed = attname in data and data[attname] != value
        data[attname] = value
        if changed and self.field.active and not data.get(REFRESHING) and get_setting("MARKDOWN_CACHE", True):
            self.field.cache(instance)


class CachedMarkdownField(MarkdownxField):
    """
    Markdown field which stores the rendered HTML next to the Markdown, so it is not rendered on every request.

    ``obj.<name>`` is the Markdown, ``obj.<name>_html`` the HTML. The field adds the HTML column
    (``<name>_cached`` by default) to the model itself.
    """

    descriptor_class = MarkdownDescriptor

    def __init__(self, *args, compiler: MarkdownCompiler | str | None = None, cache_field: str | None = None, **kwargs):
        """
        :param compiler: Callable (or its dotted path) which takes Markdown and returns HTML; defaults to
            ``MARKDOWNX_MARKDOWNIFY_FUNCTION``, the function the markdownx editor preview uses. It is looked up
            on every rendering, so it may follow settings.
        :param cache_field: Name of the HTML column, ``<name>_cached`` by default
        """
        self.compiler = compiler
        self.cache_field = cache_field
        self.html_clash = False
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        # The HTML column is in the migrations as a field of its own; the compiler is no part of the schema
        if self.cache_field is not None:
            kwargs["cache_field"] = self.cache_field
        return name, path, args, kwargs

    @property
    def cache_name(self) -> str:
        """Name of the HTML column."""
        return self.cache_field or f"{self.name}_cached"

    @property
    def active(self) -> bool:
        """Whether the field renders; a model built from migrations does not, as it may lack the HTML column."""
        return self.model.__module__ != HISTORICAL_MODULE

    def contribute_to_class(self, cls, name, private_only=False):
        super().contribute_to_class(cls, name, private_only)
        if cls.__module__ == HISTORICAL_MODULE:
            return
        if not cls._meta.abstract:
            cached = HiddenTextField(null=True)
            cached.source = self
            cls.add_to_class(self.cache_name, cached)
        html_name = f"{name}_html"
        existing = getattr(cls, html_name, None)
        self.html_clash = existing is not None and not isinstance(existing, HtmlProperty)
        setattr(cls, html_name, HtmlProperty(self.html, doc=f"HTML of {name}"))
        keep_refresh_cheap(cls)

    def check(self, **kwargs):
        errors = super().check(**kwargs)
        if not self.model._meta.abstract and self.model.__module__ != HISTORICAL_MODULE:
            fields = [field for field in self.model._meta.local_fields if field.name == self.cache_name]
            if len(fields) != 1 or getattr(fields[0], "source", None) is not self:
                errors.append(
                    checks.Error(
                        f"The model already has a field named '{self.cache_name}'.",
                        hint="CachedMarkdownField adds its HTML column itself; remove the field or pick "
                        "another cache_field.",
                        obj=self,
                        id="cached_markdown_field.E001",
                    )
                )
            if self.html_clash:
                errors.append(
                    checks.Error(
                        f"The model defines '{self.name}_html' itself, which the field replaces with the HTML of "
                        f"'{self.name}'.",
                        hint="Rename the attribute of the model.",
                        obj=self,
                        id="cached_markdown_field.E002",
                    )
                )
        return errors

    def get_compiler(self) -> MarkdownCompiler:
        """The function which renders the Markdown."""
        compiler = self.compiler
        if compiler is None:
            from markdownx.settings import MARKDOWNX_MARKDOWNIFY_FUNCTION

            compiler = MARKDOWNX_MARKDOWNIFY_FUNCTION
        if isinstance(compiler, str):
            compiler = import_string(compiler)
        return compiler

    def render(self, value: str | None) -> str | None:
        """Renders Markdown to HTML."""
        if value is None:
            return None
        return self.get_compiler()(value)

    @property
    def cache_attname(self) -> str:
        return self.model._meta.get_field(self.cache_name).attname

    def cache(self, instance: Model, force: bool = True) -> str | None:
        """
        Renders the Markdown of ``instance`` into its HTML attribute, without saving.

        :param force: Render even when the HTML was already rendered from the current Markdown
        """
        markdown = getattr(instance, self.attname)
        marker = f"_{self.name}_rendered_from"
        data = instance.__dict__
        if is_expression(markdown):
            # The database evaluates it, so there is nothing to render; the HTML is missing until it is read again
            data[self.cache_attname] = None
            data.pop(marker, None)
            return None
        if force or marker not in data or data[marker] != markdown:
            data[self.cache_attname] = self.render(markdown)
            data[marker] = markdown
        return data[self.cache_attname]

    def html(self, instance: Model) -> str | None:
        """The HTML of ``instance``, following ``MARKDOWN_CACHE`` and ``MARKDOWN_CACHE_RUNTIME``."""
        if not get_setting("MARKDOWN_CACHE", True):
            return self.render(getattr(instance, self.attname))

        cached = getattr(instance, self.cache_attname)
        if cached is not None:
            return cached

        markdown = getattr(instance, self.attname)
        if markdown is None:
            # No Markdown, no HTML; nothing is missing
            return None
        if is_expression(markdown):
            raise ValueError(f"{instance._meta.label}.{self.name} is an expression; call refresh_from_db() first")

        if not get_setting("MARKDOWN_CACHE_RUNTIME", True):
            raise ValueError(
                f"{instance._meta.label}.{self.name} has no cached HTML; run prerender or set "
                "MARKDOWN_CACHE_RUNTIME to True"
            )
        html = self.cache(instance)
        if instance.pk is not None and not instance._state.adding:
            # Only the HTML column, and without a save(): reading a field must not write anything else. It lands
            # only if the row still holds the Markdown that was rendered and no HTML, so a concurrent save of other
            # Markdown (and its HTML) is not overwritten with a stale rendering.
            manager = type(instance)._base_manager.using(instance._state.db)
            manager.filter(pk=instance.pk, **{self.name: markdown, f"{self.cache_name}__isnull": True}).update(
                **{self.cache_attname: html}
            )
        return html


def keep_refresh_cheap(model: type[Model]) -> None:
    """
    Makes ``refresh_from_db()`` of all fields skip rendering.

    It assigns the Markdown, which would render it, and then the HTML read from the row, which replaces the result.
    """
    original = model.refresh_from_db
    if getattr(original, "cached_markdown_wrapped", False):
        return

    @functools.wraps(original)
    def refresh_from_db(self, *args, **kwargs):
        fields = kwargs.get("fields", args[1] if len(args) > 1 else None)
        if fields is not None:
            # Possibly only the Markdown; assigning it renders the HTML again
            return original(self, *args, **kwargs)
        self.__dict__[REFRESHING] = True
        try:
            return original(self, *args, **kwargs)
        finally:
            self.__dict__.pop(REFRESHING, None)

    refresh_from_db.cached_markdown_wrapped = True
    model.refresh_from_db = refresh_from_db


def warn_about_stale_html(sender, update_fields=None, **kwargs):
    """
    Warns about ``save(update_fields=...)`` which stores the Markdown without the HTML column.

    A field cannot add itself to ``update_fields``, so the stored HTML would silently stop matching the Markdown.
    Django narrows ``update_fields`` to the loaded fields in the same way for a model loaded with ``only()``.
    """
    if update_fields is None or sender.__module__ == HISTORICAL_MODULE or not get_setting("MARKDOWN_CACHE", True):
        return
    for field in cached_markdown_fields(sender):
        saves_markdown = field.name in update_fields or field.attname in update_fields
        saves_html = field.cache_name in update_fields or field.cache_attname in update_fields
        if saves_markdown and not saves_html:
            warnings.warn(
                f"{sender._meta.label}.save() stores '{field.name}' without '{field.cache_name}', so the stored HTML "
                f"no longer matches the Markdown; add '{field.cache_name}' to update_fields.",
                RuntimeWarning,
                stacklevel=2,
            )


pre_save.connect(warn_about_stale_html, dispatch_uid="cached_markdown_field.warn_about_stale_html")


# Old names, used by the migrations of projects which used version 0.1
CustomMarkdownxField = MarkdownxField


def cached_markdown_fields(model: type[Model]) -> list[CachedMarkdownField]:
    """The CachedMarkdownFields of ``model``."""
    return [field for field in model._meta.concrete_fields if isinstance(field, CachedMarkdownField)]
