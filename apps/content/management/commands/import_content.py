from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.content.importing import replace_content
from apps.content.parsing import ContentError, read_content
from apps.content.rendering import render_markdown


class Command(BaseCommand):
    help = "Import the longread and exercises from the Markdown content folder."

    def add_arguments(self, parser):
        parser.add_argument("folder", type=Path)

    def handle(self, *args, **options):
        warnings = []
        try:
            content = read_content(options["folder"], warnings)
        except ContentError as error:
            raise CommandError(str(error)) from error
        for warning in warnings:
            self.stderr.write(self.style.WARNING(warning))
        replace_content(*content)
        render_markdown.cache_clear()
        self.stdout.write(self.style.SUCCESS("Content imported."))
