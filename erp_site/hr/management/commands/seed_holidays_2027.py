from django.core.management.base import BaseCommand
from hr.models import Holiday

HOLIDAYS_2027 = [
    ("2027-01-01", "New Year"),
    ("2027-01-26", "Republic Day"),
    ("2027-03-10", "Eid"),
    ("2027-03-22", "Holi"),
    ("2027-04-15", "Ram Navami"),
    ("2027-05-17", "Bakrid"),
    ("2027-08-15", "Independence Day"),
    ("2027-08-17", "Raksha Bandhan"),
    ("2027-08-25", "Janmashtami"),
    ("2027-10-02", "Gandhi Jayanti"),
    ("2027-10-09", "Dussehra"),
    ("2027-10-29", "Diwali"),
    ("2027-10-30", "Govardhan Puja"),
    ("2027-10-31", "Bhai Dooj"),
    ("2027-12-25", "Christmas"),
]


class Command(BaseCommand):
    help = "Seed the 2027 company holidays list"

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0
        for day, name in HOLIDAYS_2027:
            _, created = Holiday.objects.update_or_create(
                day=day,
                defaults={"name": name},
            )
            if created:
                created_count += 1
            else:
                updated_count += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"2027 holidays synced: {created_count} added, {updated_count} updated."
            )
        )