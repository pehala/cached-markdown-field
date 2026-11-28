# Changelog

## 0.2.0

### Fixed
- Reading a field whose HTML was not cached yet no longer saves the whole model (or inserts an unsaved one);
  only the cache column of an already stored row is written.
- The runtime cache stores the HTML rendered once, not the HTML rendered again as Markdown.
- An empty rendered HTML counts as cached instead of being rendered and saved on every read.
- The cache follows the Markdown however it was set (`obj.x_markdown = ...`, `Model(x_markdown=...)`,
  `objects.create(...)`): it is rendered again whenever the row is saved with it.
- Forms work for fields whose name contains an underscore.
- Caching is switched off by `MARKDOWN_CACHE` everywhere (assignment read the misspelled `CACHE_MARKDOWN`).

### Added
- The default compiler is `MARKDOWNX_MARKDOWNIFY_FUNCTION`, the function the markdownx editor preview uses,
  so the preview and the stored HTML match. `compiler` also accepts a dotted path.
- `prerender(queryset)` and the `prerender` management command render stored rows again,
  e.g. after the compiler changed.

### Changed
- Requires Python 3.10+, Django 4.2+, django-markdownx 4.0+ and django-composite-field 2.0+.
- Built and published with uv; releases use PyPI trusted publishing.

## 0.1

- Initial release
