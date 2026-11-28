# CachedMarkdownField for Django Models

A [django-markdownx](https://github.com/neutronX/django-markdownx) field that stores the rendered HTML next to the
Markdown, so the Markdown is not rendered again on every request.

## Installation

```shell
uv add cached-markdown-field
```

Add `cached_markdown_field` to `INSTALLED_APPS` to get the `prerender` command.

## Example

```python
class NameAndDescription(models.Model):
    name = CharField(max_length=20)
    description = CachedMarkdownField(verbose_name="Description", help_text="Markdown")

instance = NameAndDescription(description="*text*")
assert instance.description == "<p><em>text</em></p>"
```

```django
{{ instance.description|safe }}
```

The field adds two columns to the model: `description_markdown` (shown in forms with the markdownx editor) and
`description_cached` (hidden). Reading `description` returns the HTML, assigning to it sets the Markdown and renders it.
The HTML is also rendered again whenever the row is saved, so it follows the Markdown however it was changed.
`QuerySet.update()` and `bulk_update()` skip that; run `prerender` afterwards.

## Compiler

By default the Markdown is rendered by `MARKDOWNX_MARKDOWNIFY_FUNCTION`, the same function the markdownx editor
preview uses, so the preview shows what will be stored. A field can use its own one:

```python
description = CachedMarkdownField(compiler="myapp.markdown.render")  # or the callable itself
```

After changing the compiler, render the stored rows again:

```shell
python manage.py prerender               # every model with a CachedMarkdownField
python manage.py prerender shop.Item     # only some models
```

or from code: `cached_markdown_field.models.prerender(Item.objects.all())`.

## Settings

```python
# Store the rendered HTML; when False, the HTML is rendered on every read
MARKDOWN_CACHE = True

# Render and store HTML that is missing when it is read; when False, reading it raises ValueError
MARKDOWN_CACHE_RUNTIME = True
```

## Development

```shell
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

Publishing a GitHub release builds the package and uploads it to PyPI with trusted publishing.
