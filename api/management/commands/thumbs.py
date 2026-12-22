from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.core.management.base import BaseCommand

from api import thumbs
from api.models import Material


class Command(BaseCommand):
    help = "Make the pictures that materials do not have yet. Already made ones are skipped."

    def add_arguments(self, parser):
        parser.add_argument("urls", nargs="*", help="only these; default every material")
        parser.add_argument("--at-once", type=int, default=1)

    def handle(self, *args, urls, at_once, **opts):
        urls = urls or list(Material.objects.exclude(group=settings.NAV_GROUP).values_list("url", flat=True).distinct())

        def run(part):
            for url, what in thumbs.make(part):
                self.stdout.write(f"{what}\t{url}")

        with ThreadPoolExecutor(at_once) as pool:
            list(pool.map(run, [urls[n::at_once] for n in range(at_once)]))
