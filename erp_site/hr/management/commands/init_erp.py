import getpass

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.core.management.base import BaseCommand

from hr.models import User


class Command(BaseCommand):
    help = "Run migrations and, if no users exist yet, create the first admin account."

    def handle(self, *args, **options):
        call_command("migrate", interactive=False)

        if not User.objects.exists():
            emp_code = input("Admin ID: ").strip().lower()
            name = input("Admin name: ").strip()
            password = getpass.getpass("Password (8+): ")

            if len(password) < 8:
                self.stderr.write(self.style.WARNING("Warning: password is shorter than 8 characters."))

            User.objects.create(
                emp_code=emp_code,
                name=name,
                role=User.Role.ADMIN,
                pw_hash=make_password(password),
                active=True,
            )
            self.stdout.write(self.style.SUCCESS(f"Admin user '{emp_code}' created."))

        self.stdout.write(self.style.SUCCESS("Database ready."))