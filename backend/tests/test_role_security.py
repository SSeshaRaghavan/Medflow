from django.test import TestCase, Client
from django.utils import timezone
from accounts.models import User, DoctorProfile, PatientProfile
from appointments.models import Appointment, MutualRating
from prescriptions.models import Prescription
from records.models import MedicalRecord, HealthVaultItem, RecordAccessLog


class RoleSecurityTestCase(TestCase):
    def setUp(self):
        self.client = Client()

        self.patient = User.objects.create_user(
            email='pat_sec@medflow.demo',
            password='Password@123',
            first_name='SecPatient',
            last_name='One',
            role=User.Role.PATIENT,
        )
        PatientProfile.objects.create(user=self.patient, gender='Female')

        self.unrelated_patient = User.objects.create_user(
            email='pat_sec2@medflow.demo',
            password='Password@123',
            first_name='SecPatient2',
            last_name='Two',
            role=User.Role.PATIENT,
        )
        PatientProfile.objects.create(user=self.unrelated_patient, gender='Male')

        self.doctor = User.objects.create_user(
            email='doc_sec@medflow.demo',
            password='Password@123',
            first_name='SecDoctor',
            last_name='One',
            role=User.Role.DOCTOR,
        )
        DoctorProfile.objects.create(
            user=self.doctor,
            license_number='SEC-DOC-001',
            specialty='Dermatology',
            is_verified=True,
            is_accepting_patients=True,
        )

        self.admin = User.objects.create_user(
            email='admin_sec@medflow.demo',
            password='Password@123',
            first_name='SecAdmin',
            last_name='One',
            role=User.Role.ADMIN,
            is_staff=True,
        )

    def test_unauthenticated_requests_are_denied(self):
        endpoints = [
            ('/api/auth/me/', 'GET'),
            ('/api/auth/profile/patient/', 'GET'),
            ('/api/auth/profile/doctor/', 'GET'),
            ('/api/auth/admin/stats/', 'GET'),
            ('/api/appointments/my/', 'GET'),
            ('/api/appointments/doctor-queue/', 'GET'),
            ('/api/prescriptions/', 'GET'),
            ('/api/records/', 'GET'),
            ('/api/notifications/', 'GET'),
        ]
        for url, method in endpoints:
            if method == 'GET':
                res = self.client.get(url)
            else:
                res = self.client.post(url)
            self.assertEqual(res.status_code, 401, f'Expected 401 for unauthenticated {url}, got {res.status_code}')

    def test_patient_cannot_access_doctor_or_admin_endpoints(self):
        self.client.force_login(self.patient)

        res_doc_profile = self.client.get('/api/auth/profile/doctor/')
        self.assertEqual(res_doc_profile.status_code, 403)

        res_doc_queue = self.client.get('/api/appointments/doctor-queue/')
        self.assertEqual(res_doc_queue.status_code, 403)

        res_doc_stats = self.client.get('/api/auth/doctor/stats/')
        self.assertEqual(res_doc_stats.status_code, 403)

        res_admin_users = self.client.get('/api/auth/admin/users/')
        self.assertEqual(res_admin_users.status_code, 403)

        res_admin_stats = self.client.get('/api/auth/admin/stats/')
        self.assertEqual(res_admin_stats.status_code, 403)

        res_verify_doc = self.client.post('/api/auth/admin/doctors/1/verify/')
        self.assertEqual(res_verify_doc.status_code, 403)

    def test_doctor_cannot_access_patient_or_admin_endpoints(self):
        self.client.force_login(self.doctor)

        res_pat_profile = self.client.get('/api/auth/profile/patient/')
        self.assertEqual(res_pat_profile.status_code, 403)

        res_admin_users = self.client.get('/api/auth/admin/users/')
        self.assertEqual(res_admin_users.status_code, 403)

        res_admin_stats = self.client.get('/api/auth/admin/stats/')
        self.assertEqual(res_admin_stats.status_code, 403)

    def test_doctor_cannot_access_unassigned_patient_records(self):
        MedicalRecord.objects.create(
            patient=self.unrelated_patient,
            chief_complaint='Headache',
            diagnosis='Tension headache',
            clinical_notes='Confidential patient notes',
        )

        self.client.force_login(self.doctor)
        res = self.client.get(f'/api/records/?patient_id={self.unrelated_patient.id}')
        self.assertEqual(res.status_code, 200)
        data = res.json().get('results', res.json())
        self.assertEqual(len(data), 0)

    def test_admin_has_proper_access(self):
        self.client.force_login(self.admin)
        res_users = self.client.get('/api/auth/admin/users/')
        self.assertEqual(res_users.status_code, 200)

        res_stats = self.client.get('/api/auth/admin/stats/')
        self.assertEqual(res_stats.status_code, 200)
        self.assertIn('total_users', res_stats.json())

    def test_unrelated_doctor_cannot_read_shared_health_vault(self):
        HealthVaultItem.objects.create(
            patient=self.unrelated_patient,
            title='Private MRI Report',
            shared_with_doctor_until=timezone.now() + timezone.timedelta(hours=12),
        )
        self.client.force_login(self.doctor)
        res = self.client.get(f'/api/records/vault/?patient_id={self.unrelated_patient.id}')
        self.assertEqual(res.status_code, 403)

    def test_social_login_cannot_escalate_to_admin_or_auto_verify_doctor(self):
        res_admin = self.client.post('/api/auth/social-login/', {
            'email': 'attacker@medflow.demo',
            'role': 'admin',
        }, content_type='application/json')
        self.assertEqual(res_admin.status_code, 403)

        res_existing_admin = self.client.post('/api/auth/social-login/', {
            'email': self.admin.email,
            'role': 'patient',
        }, content_type='application/json')
        self.assertEqual(res_existing_admin.status_code, 403)

        res_doc = self.client.post('/api/auth/social-login/', {
            'email': 'new_oauth_doc@medflow.demo',
            'role': 'doctor',
        }, content_type='application/json')
        self.assertEqual(res_doc.status_code, 200)
        doc_user = User.objects.get(email='new_oauth_doc@medflow.demo')
        self.assertFalse(doc_user.doctor_profile.is_verified)

    def test_mutual_rating_hides_internal_notes_from_patient_and_blocks_strangers(self):
        appt = Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            queue_number=1,
            scheduled_date=timezone.localdate(),
            chief_complaint='Follow-up',
            status=Appointment.Status.COMPLETED,
        )
        MutualRating.objects.create(
            appointment=appt,
            patient=self.patient,
            doctor=self.doctor,
            patient_star_rating=5,
            doctor_internal_notes='Staff-only observation',
        )

        self.client.force_login(self.unrelated_patient)
        stranger_res = self.client.get(f'/api/appointments/{appt.id}/rate/')
        self.assertEqual(stranger_res.status_code, 403)

        self.client.force_login(self.patient)
        pat_res = self.client.get(f'/api/appointments/{appt.id}/rate/')
        self.assertEqual(pat_res.status_code, 200)
        self.assertNotIn('doctor_internal_notes', pat_res.json())

    def test_record_and_prescription_access_creates_audit_log_and_blocks_strangers(self):
        rx = Prescription.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            diagnosis='Routine check',
            status=Prescription.Status.FINALIZED,
            finalized_at=timezone.now(),
        )
        self.client.force_login(self.unrelated_patient)
        stranger_pdf = self.client.get(f'/api/prescriptions/{rx.id}/pdf/')
        self.assertEqual(stranger_pdf.status_code, 403)

        self.client.force_login(self.patient)
        ok_pdf = self.client.get(f'/api/prescriptions/{rx.id}/pdf/')
        self.assertEqual(ok_pdf.status_code, 200)
        self.assertTrue(
            RecordAccessLog.objects.filter(
                actor=self.patient,
                action='download_rx_pdf',
                resource_id=str(rx.id),
            ).exists()
        )

