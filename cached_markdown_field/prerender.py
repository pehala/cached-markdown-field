"""Prerendering the Markdown of rows that are already stored."""

from collections.abc import Iterable, Iterator

from django.db.models import Model, QuerySet

from cached_markdown_field.models import CachedMarkdownField, cached_markdown_fields

# Rows prerendered per round trip unless told otherwise
PRERENDER_BATCH_SIZE = 1000


def select_fields(model: type[Model], fields: Iterable[str] | None) -> list[CachedMarkdownField]:
    """The CachedMarkdownFields of ``model`` named in ``fields``; all of them by default."""
    sources = cached_markdown_fields(model)
    if fields is None:
        return sources
    wanted = set(fields)
    unknown = wanted - {field.name for field in sources}
    if unknown:
        raise ValueError(f"{model._meta.label} has no CachedMarkdownField named {', '.join(sorted(unknown))}")
    return [field for field in sources if field.name in wanted]


def iter_prerender(
    queryset: QuerySet, fields: Iterable[str] | None = None, batch_size: int | None = None
) -> Iterator[Model]:
    """
    Like :func:`prerender`, but yields the rows whose HTML changed once they are stored, without keeping them.

    The names in ``fields`` are checked right away, the rows only as the iterator is consumed.
    """
    sources = select_fields(queryset.model, fields)
    return prerender_in_batches(queryset, sources, batch_size)


def prerender_in_batches(
    queryset: QuerySet, sources: list[CachedMarkdownField], batch_size: int | None
) -> Iterator[Model]:
    """Prerenders ``sources`` of the rows of ``queryset``, storing and yielding the changed ones batch by batch."""
    if not sources:
        return
    manager = queryset.model._base_manager.using(queryset.db)
    names = [field.cache_name for field in sources]
    chunk = batch_size or PRERENDER_BATCH_SIZE
    pending: list[Model] = []
    for instance in queryset.iterator(chunk_size=chunk):
        before = [getattr(instance, field.cache_attname) for field in sources]
        after = [field.cache(instance) for field in sources]
        if before != after:
            pending.append(instance)
        if len(pending) >= chunk:
            manager.bulk_update(pending, names, batch_size=batch_size)
            yield from pending
            pending = []
    if pending:
        manager.bulk_update(pending, names, batch_size=batch_size)
        yield from pending


def prerender(queryset: QuerySet, fields: Iterable[str] | None = None, batch_size: int | None = None) -> list[Model]:
    """
    Renders the Markdown of every row of ``queryset`` again and stores the HTML that changed.

    Useful after the compiler or its configuration changed. The rows are stored in batches as they are read.

    :param queryset: Rows to prerender
    :param fields: Names of the CachedMarkdownFields to prerender; all of them by default
    :param batch_size: Rows stored per query; ``bulk_update`` also gets it
    :return: The rows whose HTML changed
    :raises ValueError: If ``fields`` names a field the model does not have
    """
    return list(iter_prerender(queryset, fields, batch_size))
