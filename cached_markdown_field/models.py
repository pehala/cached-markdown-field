"""Composite model field that stores Markdown together with its rendered HTML."""

from collections.abc import Callable, Iterable

from composite_field import CompositeField
from django.conf import settings
from django.db.models import Model, QuerySet, TextField
from django.utils.module_loading import import_string
from markdownx.models import MarkdownxField

MarkdownCompiler = Callable[[str], str]


def get_setting(key: str, default: bool) -> bool:
    """The Django setting ``key``, or ``default`` when it is not set."""
    return getattr(settings, key, default)


class CustomMarkdownxField(MarkdownxField):
    """Markdown subfield; a form writes it through the composite field, so the HTML is rendered at once."""

    composite: "CachedMarkdownField"

    def save_form_data(self, instance, data):
        setattr(instance, self.composite.name, data)


class HiddenTextField(TextField):
    """HTML subfield, left out of forms; it renders the Markdown again whenever the row is saved with it."""

    composite: "CachedMarkdownField"

    def formfield(self, **kwargs):
        return None

    def pre_save(self, model_instance, add):
        if get_setting("MARKDOWN_CACHE", True):
            setattr(model_instance, self.attname, self.composite.render_instance(model_instance))
        return super().pre_save(model_instance, add)


class CachedMarkdownField(CompositeField):
    """
    Markdown field which stores the rendered HTML next to the Markdown, so it is not rendered on every request.

    Reading the field returns the HTML, assigning to it sets the Markdown (and renders the HTML).
    """

    markdown = CustomMarkdownxField()
    cached = HiddenTextField(null=True)

    def __init__(
        self,
        compiler: MarkdownCompiler | str | None = None,
        prefix=None,
        default=None,
        verbose_name=None,
        help_text=None,
    ):
        """
        Creates new CachedMarkdownField

        :param compiler: Callable (or its dotted path) which takes Markdown and returns HTML; defaults to
            ``MARKDOWNX_MARKDOWNIFY_FUNCTION``, the function the markdownx editor preview uses
        :param prefix: Prefix for generated fields, passed to CompositeField
        :param default: Default value, passed to CompositeField
        :param verbose_name: Verbose name
        :param help_text: Help text
        """
        super().__init__(prefix, default, verbose_name)
        self._compiler = compiler
        self["markdown"].composite = self
        self["cached"].composite = self
        if verbose_name:
            self["markdown"].verbose_name = verbose_name
        if help_text:
            self["markdown"].help_text = help_text

    @property
    def compiler(self) -> MarkdownCompiler:
        """The function which renders the Markdown, resolved on first use."""
        compiler = self._compiler
        if compiler is None:
            from markdownx.settings import MARKDOWNX_MARKDOWNIFY_FUNCTION

            compiler = MARKDOWNX_MARKDOWNIFY_FUNCTION
        if isinstance(compiler, str):
            compiler = import_string(compiler)
        self._compiler = compiler
        return compiler

    def render(self, value: str | None) -> str | None:
        """Renders Markdown to HTML."""
        if value is None:
            return None
        return self.compiler(value)

    def render_instance(self, model: Model) -> str | None:
        """Renders the Markdown currently stored on ``model``."""
        return self.render(self.get_proxy(model).markdown)

    def get(self, model):
        proxy = self.get_proxy(model)
        if not get_setting("MARKDOWN_CACHE", True):
            return self.render(proxy.markdown)

        if proxy.cached is not None:
            return proxy.cached

        if not get_setting("MARKDOWN_CACHE_RUNTIME", True):
            raise ValueError(
                "Attempted to access markdown field which wasn't cached, cache it manually or set "
                "MARKDOWN_CACHE_RUNTIME to true"
            )
        value = self.render(proxy.markdown)
        proxy.cached = value
        if model.pk is not None and not model._state.adding:
            # Only the cache column, and without a save(): reading a field must not write anything else
            type(model)._base_manager.filter(pk=model.pk).update(**{self["cached"].attname: value})
        return value

    def set(self, model, value):
        proxy = self.get_proxy(model)
        proxy.markdown = value
        if get_setting("MARKDOWN_CACHE", True):
            proxy.cached = self.render(value)


def cached_markdown_fields(model: type[Model]) -> list[CachedMarkdownField]:
    """The CachedMarkdownFields of ``model``."""
    return [field for field in model._meta.private_fields if isinstance(field, CachedMarkdownField)]


def prerender(queryset: QuerySet, fields: Iterable[str] | None = None, batch_size: int | None = None) -> int:
    """
    Renders the Markdown of every row of ``queryset`` again and stores the HTML that changed.

    Useful after the compiler or its configuration changed.

    :param queryset: Rows to render
    :param fields: Names of the CachedMarkdownFields to render; all of them by default
    :param batch_size: Passed to ``bulk_update``
    :return: Number of rows whose HTML changed
    """
    composites = cached_markdown_fields(queryset.model)
    if fields is not None:
        wanted = set(fields)
        composites = [field for field in composites if field.name in wanted]
    attnames = [field["cached"].attname for field in composites]
    if not attnames:
        return 0

    changed = []
    for instance in queryset.iterator():
        dirty = False
        for field in composites:
            attname = field["cached"].attname
            html = field.render_instance(instance)
            if getattr(instance, attname) != html:
                setattr(instance, attname, html)
                dirty = True
        if dirty:
            changed.append(instance)
    queryset.model._base_manager.bulk_update(changed, attnames, batch_size=batch_size)
    return len(changed)
