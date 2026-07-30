from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.validation.models import DisposableDomain, FreeProviderDomain
from apps.validation.services import disposable as disposable_service
from apps.validation.services import free_provider as free_provider_service

DATA_DIR = Path(settings.BASE_DIR) / "data"


class Command(BaseCommand):
    help = "Load the seed disposable-domain and free-provider lists from data/ into the database."

    def handle(self, *args, **options):
        disposable_count = self._load_disposable_domains()
        free_provider_count = self._load_free_provider_domains()

        # Refresh the Redis sets immediately so new rows are visible right
        # away instead of waiting for the next lazy warm-on-miss.
        disposable_service.warm_cache()
        free_provider_service.warm_cache()

        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {disposable_count} disposable domains and "
                f"{free_provider_count} free-provider domains."
            )
        )

    def _load_disposable_domains(self):
        path = DATA_DIR / "disposable_domains.txt"
        count = 0
        for line in self._read_lines(path):
            domain = line.lower()
            _, created = DisposableDomain.objects.get_or_create(
                domain=domain, defaults={"source": "seed:data/disposable_domains.txt"}
            )
            count += created
        return count

    def _load_free_provider_domains(self):
        path = DATA_DIR / "free_providers.txt"
        count = 0
        for line in self._read_lines(path):
            domain, _, provider_name = line.partition(",")
            domain = domain.strip().lower()
            if not domain:
                continue
            _, created = FreeProviderDomain.objects.get_or_create(
                domain=domain, defaults={"provider_name": provider_name.strip()}
            )
            count += created
        return count

    @staticmethod
    def _read_lines(path):
        if not path.exists():
            return []
        lines = []
        for raw_line in path.read_text().splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            lines.append(line)
        return lines
