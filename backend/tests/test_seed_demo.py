from io import StringIO
from django.core.management import call_command
from django.test import TestCase
from accounts.models import User, DoctorProfile
from appointments.models import Appointment


class SeedDemoCommandTestCase(TestCase):
    def test_seed_demo_is_idempotent(self):
        out1 = StringIO()
        call_command('seed_demo', stdout=out1)
        self.assertIn('seeded successfully', out1.getvalue())

        first_user_count = User.objects.count()
        first_doc_count = DoctorProfile.objects.count()
        first_appt_count = Appointment.objects.count()

        self.assertGreaterEqual(first_user_count, 7)
        self.assertEqual(first_doc_count, 4)
        self.assertEqual(first_appt_count, 3)

        # Running a second time must not duplicate records or crash
        out2 = StringIO()
        call_command('seed_demo', stdout=out2)
        self.assertEqual(User.objects.count(), first_user_count)
        self.assertEqual(DoctorProfile.objects.count(), first_doc_count)
        self.assertEqual(Appointment.objects.count(), first_appt_count)

    def test_seed_demo_reset_with_yes(self):
        call_command('seed_demo')
        out = StringIO()
        call_command('seed_demo', '--reset', '--yes', stdout=out)
        self.assertIn('Existing demo data cleared', out.getvalue())
        self.assertEqual(DoctorProfile.objects.count(), 4)
        self.assertEqual(Appointment.objects.count(), 3)
