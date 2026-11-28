# Changelog

## 1.0.0

### Changed (breaking)
- `CachedMarkdownField` is a `MarkdownxField` that adds its HTML column itself; it no longer depends on
  django-composite-field. `obj.<name>` is now the Markdown (it was the HTML) and `obj.<name>_html` the HTML.
  The Markdown column is `<name>` (was `<name>_markdown`), the HTML column stays `<name>_cached` and can be
  named with `cache_field=`. Moving from 0.1 needs a migration renaming `<name>_markdown` to `<name>`.
- The default compiler is `MARKDOWNX_MARKDOWNIFY_FUNCTION`, the function the markdownx editor preview uses,
  so the preview and the stored HTML match. `compiler` also accepts a dotted path. It is looked up on every
  rendering, so a compiler chosen by settings is followed.
- Requires Python 3.10+, Django 4.2+ and django-markdownx 4.0+.
- Built and published with uv. A pushed version tag publishes to PyPI with trusted publishing and creates the
  GitHub release with the changelog section as its notes.

### Fixed
- Reading HTML that was not cached yet no longer saves the whole model (or inserts an unsaved one); only the
  HTML column of an already stored row is written, with the HTML rendered once. It is written only if the row
  still holds the Markdown that was rendered, so a concurrent change is not overwritten with stale HTML, and to
  the database the row was read from.
- A missing (`NULL`) Markdown has no HTML and is not looked up again on every read.
- An empty HTML counts as cached instead of being rendered and saved on every read.
- The HTML follows the Markdown however it was changed: assigning the Markdown renders it, and the first save of
  an instance renders it again, so a changed compiler is picked up too.
- Assigning an expression such as `F("text")` no longer renders the expression; `refresh_from_db()` no longer
  renders the Markdown it is about to replace the HTML of.
- Models built from migrations (`RunPython`) do not render on assignment.
- Forms work for fields whose name contains an underscore.
- Caching is switched off by `MARKDOWN_CACHE` everywhere (assignment read the misspelled `CACHE_MARKDOWN`).

### Added
- `prerender(queryset)` and the `prerender` management command render stored rows again and return or
  report the rows that changed. They store the rows in batches (`batch_size`, `--batch-size`), render the rows of
  a proxy or multi-table model once, and raise on a field name the model does not have.
- A system check (`cached_markdown_field.E001`) for a model that declares the HTML column itself, and one
  (`E002`) for a model that defines `<name>_html` itself.
- A `RuntimeWarning` for `save(update_fields=[...])` that stores the Markdown without the HTML column.

## 0.1

- Initial release
