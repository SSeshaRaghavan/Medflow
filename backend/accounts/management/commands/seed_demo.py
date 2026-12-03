import uuid
from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from accounts.models import User, DoctorProfile, PatientProfile
from appointments.models import Appointment
from notifications.models import Notification
from prescriptions.models import Prescription, PrescriptionItem
from records.models import HealthVaultItem, MedicalRecord


class Command(BaseCommand):
    help = 'Idempotently seeds synthetic demo data (no real personal identifiers).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Delete existing synthetic demo records before re-seeding (asks confirmation).',
        )
        parser.add_argument(
            '--yes',
            action='store_true',
            help='Skip interactive confirmation when combined with --reset.',
        )

    def handle(self, *args, **options):
        if options['reset']:
            if not options['yes']:
                confirm = input(
                    'WARNING: --reset will wipe appointments, prescriptions, medical records, '
                    'and demo users. Type RESET to confirm: '
                ).strip()
                if confirm != 'RESET':
                    self.stdout.write(self.style.WARNING('Reset aborted.'))
                    return

            with transaction.atomic():
                PrescriptionItem.objects.all().delete()
                Prescription.objects.all().delete()
                MedicalRecord.objects.all().delete()
                HealthVaultItem.objects.all().delete()
                Notification.objects.all().delete()
                Appointment.objects.all().delete()
                User.objects.filter(email__endswith='@medflow.demo').delete()
            self.stdout.write(self.style.WARNING('Existing demo data cleared.'))

        with transaction.atomic():
            self._seed_all()

        self.stdout.write(self.style.SUCCESS('MedFlow synthetic demo data seeded successfully.'))

    def _seed_all(self):
        admin_user, created = User.objects.get_or_create(
            email='admin@medflow.demo',
            defaults={
                'first_name': 'System',
                'last_name': 'Admin',
                'role': User.Role.ADMIN,
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created or not admin_user.has_usable_password():
            admin_user.set_password('Admin@1234')
            admin_user.save()

        doctors_spec = [
            {
                'email': 'dr.sharma@medflow.demo',
                'first_name': 'Priya',
                'last_name': 'Sharma',
                'phone': '+91-0000000101',
                'profile': {
                    'license_number': 'DEMO-MCI-001',
                    'specialty': 'General Physician',
                    'sub_specialty': 'Preventive Medicine',
                    'years_of_experience': 12,
                    'bio': 'Synthetic demo profile: General physician focusing on fever, respiratory care, and preventive health.',
                    'clinic_name': 'MedFlow Demo Clinic — Central',
                    'clinic_address': 'Demo Block A, Indiranagar, Bengaluru',
                    'consultation_fee': 500.00,
                    'availability_status': DoctorProfile.Availability.AVAILABLE,
                    'is_verified': True,
                    'is_accepting_patients': True,
                    'avg_consultation_minutes': 15,
                    'max_queue_size': 20,
                },
            },
            {
                'email': 'dr.patel@medflow.demo',
                'first_name': 'Rajesh',
                'last_name': 'Patel',
                'phone': '+91-0000000102',
                'profile': {
                    'license_number': 'DEMO-MCI-002',
                    'specialty': 'Dermatology',
                    'sub_specialty': 'Clinical Dermatology',
                    'years_of_experience': 9,
                    'bio': 'Synthetic demo profile: Dermatologist handling skin rashes, eczema, and allergies.',
                    'clinic_name': 'MedFlow Demo Skin Care',
                    'clinic_address': 'Demo Tower 2, Bandra West, Mumbai',
                    'consultation_fee': 800.00,
                    'availability_status': DoctorProfile.Availability.AVAILABLE,
                    'is_verified': True,
                    'is_accepting_patients': True,
                    'avg_consultation_minutes': 20,
                    'max_queue_size': 15,
                },
            },
            {
                'email': 'dr.iyer@medflow.demo',
                'first_name': 'Meena',
                'last_name': 'Iyer',
                'phone': '+91-0000000103',
                'profile': {
                    'license_number': 'DEMO-MCI-003',
                    'specialty': 'Paediatrics',
                    'sub_specialty': 'Child Wellness',
                    'years_of_experience': 15,
                    'bio': 'Synthetic demo profile: Paediatrician supporting infant and adolescent non-critical care.',
                    'clinic_name': 'MedFlow Demo Child Care',
                    'clinic_address': 'Demo Avenue, Adyar, Chennai',
                    'consultation_fee': 600.00,
                    'availability_status': DoctorProfile.Availability.BUSY,
                    'is_verified': True,
                    'is_accepting_patients': True,
                    'avg_consultation_minutes': 20,
                    'max_queue_size': 15,
                },
            },
            {
                'email': 'dr.nair@medflow.demo',
                'first_name': 'Arjun',
                'last_name': 'Nair',
                'phone': '+91-0000000104',
                'profile': {
                    'license_number': 'DEMO-MCI-004',
                    'specialty': 'Cardiology',
                    'sub_specialty': 'Non-Invasive Cardiology',
                    'years_of_experience': 11,
                    'bio': 'Synthetic demo profile: Cardiologist for routine BP checks, ECG review, and follow-ups.',
                    'clinic_name': 'MedFlow Demo Heart Clinic',
                    'clinic_address': 'Demo Sector 4, Jubilee Hills, Hyderabad',
                    'consultation_fee': 900.00,
                    'availability_status': DoctorProfile.Availability.AVAILABLE,
                    'is_verified': True,
                    'is_accepting_patients': True,
                    'avg_consultation_minutes': 20,
                    'max_queue_size': 12,
                },
            },
        ]

        doctors = {}
        for d in doctors_spec:
            prof_data = d['profile']
            user, created = User.objects.get_or_create(
                email=d['email'],
                defaults={
                    'first_name': d['first_name'],
                    'last_name': d['last_name'],
                    'phone': d['phone'],
                    'role': User.Role.DOCTOR,
                },
            )
            if created:
                user.set_password('Doctor@1234')
                user.save()
            DoctorProfile.objects.get_or_create(user=user, defaults=prof_data)
            doctors[d['email']] = user

        patients_spec = [
            {
                'email': 'alice@medflow.demo',
                'first_name': 'Alice',
                'last_name': 'Johnson',
                'phone': '+91-0000000201',
                'profile': {
                    'gender': 'Female',
                    'blood_group': 'O+',
                    'date_of_birth': date(1992, 5, 14),
                    'allergies': 'Penicillin (mild rash)',
                    'chronic_conditions': 'Seasonal allergic rhinitis',
                    'emergency_contact_name': 'Synthetic Contact A',
                    'emergency_contact_phone': '+91-0000000901',
                },
            },
            {
                'email': 'bob@medflow.demo',
                'first_name': 'Bob',
                'last_name': 'Williams',
                'phone': '+91-0000000202',
                'profile': {
                    'gender': 'Male',
                    'blood_group': 'A+',
                    'date_of_birth': date(1987, 8, 22),
                    'allergies': 'None reported',
                    'chronic_conditions': 'Mild hypertension',
                    'emergency_contact_name': 'Synthetic Contact B',
                    'emergency_contact_phone': '+91-0000000902',
                },
            },
        ]

        patients = {}
        for p in patients_spec:
            user, created = User.objects.get_or_create(
                email=p['email'],
                defaults={
                    'first_name': p['first_name'],
                    'last_name': p['last_name'],
                    'phone': p['phone'],
                    'role': User.Role.PATIENT,
                },
            )
            if created:
                user.set_password('Patient@1234')
                user.save()
            PatientProfile.objects.get_or_create(user=user, defaults=p['profile'])
            patients[p['email']] = user

        today = timezone.localdate()
        yesterday = today - timedelta(days=1)

        alice = patients['alice@medflow.demo']
        bob = patients['bob@medflow.demo']
        sharma = doctors['dr.sharma@medflow.demo']
        patel = doctors['dr.patel@medflow.demo']

        completed_appt, _ = Appointment.objects.get_or_create(
            doctor=sharma,
            queue_number=1,
            scheduled_date=yesterday,
            defaults={
                'patient': alice,
                'status': Appointment.Status.COMPLETED,
                'chief_complaint': 'Low-grade fever and throat irritation (synthetic demo case)',
                'time_slot': '10:00 AM',
                'payment_status': 'paid',
                'payment_id': 'DEMO-TXN-1001',
                'consultation_fee': 500.00,
                'platform_fee': 15.00,
                'doctor_commission': 50.00,
                'consultation_started_at': timezone.now() - timedelta(days=1, minutes=20),
                'consultation_ended_at': timezone.now() - timedelta(days=1, minutes=5),
            },
        )

        Appointment.objects.get_or_create(
            doctor=sharma,
            queue_number=1,
            scheduled_date=today,
            defaults={
                'patient': bob,
                'status': Appointment.Status.WAITING,
                'chief_complaint': 'Recurring tension headache and fatigue (synthetic demo case)',
                'time_slot': '10:30 AM',
                'payment_status': 'paid',
                'payment_id': 'DEMO-TXN-1002',
                'consultation_fee': 500.00,
                'platform_fee': 15.00,
                'doctor_commission': 50.00,
                'estimated_wait_minutes': 0,
            },
        )

        Appointment.objects.get_or_create(
            doctor=patel,
            queue_number=1,
            scheduled_date=today,
            defaults={
                'patient': alice,
                'status': Appointment.Status.IN_CONSULTATION,
                'chief_complaint': 'Dry skin patch on forearm (synthetic demo case)',
                'time_slot': '11:00 AM',
                'payment_status': 'paid',
                'payment_id': 'DEMO-TXN-1003',
                'consultation_fee': 800.00,
                'platform_fee': 15.00,
                'doctor_commission': 80.00,
                'consultation_started_at': timezone.now() - timedelta(minutes=5),
            },
        )

        rx, rx_created = Prescription.objects.get_or_create(
            appointment=completed_appt,
            defaults={
                'doctor': sharma,
                'patient': alice,
                'status': Prescription.Status.FINALIZED,
                'diagnosis': 'Acute Viral Pharyngitis (Demo)',
                'notes': 'Warm saline gargles and adequate hydration.',
                'finalized_at': timezone.now() - timedelta(days=1),
            },
        )
        if rx_created:
            PrescriptionItem.objects.create(
                prescription=rx,
                medication_name='Paracetamol 650mg',
                dosage='1 Tablet',
                frequency='1-0-1',
                duration='3 days',
                instructions='After food if fever > 100F',
                quantity=6,
            )

        MedicalRecord.objects.get_or_create(
            appointment=completed_appt,
            defaults={
                'patient': alice,
                'doctor': sharma,
                'chief_complaint': completed_appt.chief_complaint,
                'diagnosis': 'Acute Viral Pharyngitis (Demo)',
                'clinical_notes': 'Afebrile on review; vitals stable.',
                'treatment_plan': 'Symptomatic management for 3 days.',
                'follow_up_date': today + timedelta(days=4),
            },
        )

        HealthVaultItem.objects.get_or_create(
            patient=alice,
            title='Synthetic Complete Blood Count (CBC)',
            defaults={
                'category': 'lab_report',
                'file_url': 'demo/vault/sample_cbc_synthetic.pdf',
                'file_size': '420 KB',
                'is_encrypted': True,
            },
        )
