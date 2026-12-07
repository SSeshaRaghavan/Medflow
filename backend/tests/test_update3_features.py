from datetime import date, timedelta
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient
from accounts.models import User, DoctorProfile, PatientProfile
from appointments.models import Appointment
from notifications.models import Notification, PushSubscription
from records.models import BloodWork, RecordAccessLog


class Update3FeaturesTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.patient = User.objects.create_user(
            email='u3_pat@medflow.demo',
            password='Password@123',
            first_name='Aarav',
            last_name='Nair',
            role=User.Role.PATIENT,
        )
        PatientProfile.objects.create(
            user=self.patient,
            date_of_birth=date(1994, 4, 10),
            gender='Male',
            blood_group='B+',
        )

        self.doctor = User.objects.create_user(
            email='u3_doc@medflow.demo',
            password='Password@123',
            first_name='Priya',
            last_name='Sharma',
            role=User.Role.DOCTOR,
        )
        DoctorProfile.objects.create(
            user=self.doctor,
            license_number='U3-MCI-001',
            specialty='General Physician',
            consultation_fee=500.00,
            is_verified=True,
            is_accepting_patients=True,
            availability_status='available',
        )

        self.other_doctor = User.objects.create_user(
            email='u3_doc2@medflow.demo',
            password='Password@123',
            first_name='Other',
            last_name='Doctor',
            role=User.Role.DOCTOR,
        )
        DoctorProfile.objects.create(
            user=self.other_doctor,
            license_number='U3-MCI-002',
            specialty='Dermatology',
            consultation_fee=700.00,
            is_verified=True,
            is_accepting_patients=True,
        )

    def test_booking_and_cancel_notify_doctor_plus_unread_and_push_subscribe(self):
        self.client.force_authenticate(user=self.patient)
        book_res = self.client.post('/api/appointments/book/', {
            'doctor_id': str(self.doctor.id),
            'chief_complaint': 'Persistent cough and fever',
            'scheduled_date': str(date.today() + timedelta(days=1)),
            'time_slot': '10:30 AM',
        }, format='json')
        self.assertEqual(book_res.status_code, 201)
        appt_id = book_res.data['id']

        notif = Notification.objects.filter(
            recipient=self.doctor,
            notification_type='booking_created',
            booking_id=appt_id,
        ).first()
        self.assertIsNotNone(notif)
        self.assertIn('Aarav Nair', notif.message)

        self.client.force_authenticate(user=self.doctor)
        count_res = self.client.get('/api/notifications/unread-count/')
        self.assertEqual(count_res.status_code, 200)
        self.assertEqual(count_res.data['unread_count'], 1)

        sub_res = self.client.post('/api/push/subscribe/', {
            'endpoint': 'https://push.example.invalid/sub/123',
            'keys': {'p256dh': 'test_p256dh_key', 'auth': 'test_auth_key'},
        }, format='json')
        self.assertEqual(sub_res.status_code, 201)
        self.assertTrue(PushSubscription.objects.filter(user=self.doctor).exists())

        read_all_res = self.client.post('/api/notifications/read-all/')
        self.assertEqual(read_all_res.status_code, 200)
        self.assertEqual(self.client.get('/api/notifications/unread-count/').data['unread_count'], 0)

        # Patient cancels -> doctor receives booking_cancelled notification
        self.client.force_authenticate(user=self.patient)
        cancel_res = self.client.post(f'/api/appointments/{appt_id}/cancel/', {'reason': 'Rescheduling'}, format='json')
        self.assertEqual(cancel_res.status_code, 200)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.doctor,
                notification_type='booking_cancelled',
                booking_id=appt_id,
            ).exists()
        )

    def test_my_patients_detail_bloodwork_validation_complete_and_isolation(self):
        appt = Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            queue_number=1,
            scheduled_date=date.today(),
            time_slot='11:00 AM',
            status=Appointment.Status.WAITING,
            chief_complaint='Fatigue and dizziness',
        )

        # Unrelated doctor must get 403
        self.client.force_authenticate(user=self.other_doctor)
        forbidden = self.client.get(f'/api/doctor/patients/{self.patient.id}/')
        self.assertEqual(forbidden.status_code, 403)

        # Assigned doctor sees patient under upcoming
        self.client.force_authenticate(user=self.doctor)
        upcoming = self.client.get('/api/doctor/patients/?status=upcoming&search=Aarav')
        self.assertEqual(upcoming.status_code, 200)
        self.assertEqual(len(upcoming.data['results']), 1)

        detail = self.client.get(f'/api/doctor/patients/{self.patient.id}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['patient']['blood_group'], 'B+')
        self.assertTrue(RecordAccessLog.objects.filter(actor=self.doctor, action='view_patient_detail').exists())

        # Add prescription for visit
        rx_res = self.client.post(f'/api/visits/{appt.id}/prescriptions/', {
            'diagnosis': 'Iron deficiency',
            'medicine_name': 'Ferrous Sulfate',
            'dosage': '1 Tablet',
            'frequency': '1-0-0',
            'duration': '30 days',
        }, format='json')
        self.assertEqual(rx_res.status_code, 201)

        # Reject invalid blood-work file type
        bad_file = SimpleUploadedFile('malware.exe', b'MZ...', content_type='application/octet-stream')
        bad_bw = self.client.post(f'/api/patients/{self.patient.id}/blood-work/', {
            'test_name': 'CBC',
            'value': '12.1',
            'report_file': bad_file,
        })
        self.assertEqual(bad_bw.status_code, 400)

        # Accept valid PDF blood work
        good_pdf = SimpleUploadedFile('cbc.pdf', b'%PDF-1.4 test', content_type='application/pdf')
        good_bw = self.client.post(f'/api/patients/{self.patient.id}/blood-work/', {
            'test_name': 'Hemoglobin',
            'value': '13.5',
            'unit': 'g/dL',
            'reference_range': '13.0-17.0',
            'report_file': good_pdf,
        })
        self.assertEqual(good_bw.status_code, 201)
        self.assertTrue(BloodWork.objects.filter(patient=self.patient, test_name='Hemoglobin').exists())

        # Completing visit moves patient from upcoming to treated
        comp = self.client.patch(f'/api/visits/{appt.id}/complete/', {'notes': 'Follow up in 4 weeks'}, format='json')
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(len(self.client.get('/api/doctor/patients/?status=upcoming').data['results']), 0)
        self.assertEqual(len(self.client.get('/api/doctor/patients/?status=treated').data['results']), 1)
