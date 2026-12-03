import time
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import User, DoctorProfile, PatientProfile
from appointments.models import Appointment
from appointments.services import match_and_rank_doctors
from appointments.analytics import get_workload_analytics


class MatchingPerformanceTestCase(TestCase):
    def setUp(self):
        for i in range(15):
            doc = User.objects.create_user(
                email=f'perf_doc_{i}@medflow.demo',
                password='Password@123',
                first_name=f'Doctor{i}',
                last_name='Test',
                role=User.Role.DOCTOR,
            )
            specialty = 'Cardiology' if i < 5 else 'Dermatology' if i < 10 else 'General Physician'
            status = 'available' if i % 2 == 0 else 'busy'
            DoctorProfile.objects.create(
                user=doc,
                license_number=f'PERF-MCI-{i}',
                specialty=specialty,
                years_of_experience=i + 2,
                availability_status=status,
                is_verified=True,
                is_accepting_patients=True,
                max_queue_size=20,
                avg_consultation_minutes=15,
            )

        self.patient = User.objects.create_user(
            email='perf_patient@medflow.demo',
            password='Password@123',
            first_name='PerfPatient',
            last_name='One',
            role=User.Role.PATIENT,
        )
        PatientProfile.objects.create(user=self.patient)

        self.admin = User.objects.create_superuser(
            email='perf_admin@medflow.demo',
            password='Password@123',
            first_name='Perf',
            last_name='Admin',
        )

        self.doc0 = User.objects.get(email='perf_doc_0@medflow.demo')
        self.doc2 = User.objects.get(email='perf_doc_2@medflow.demo')
        Appointment.objects.create(
            patient=self.patient,
            doctor=self.doc0,
            scheduled_date=timezone.localdate(),
            queue_number=1,
            status=Appointment.Status.WAITING,
            chief_complaint='Chest tightness',
            payment_status='paid',
        )
        Appointment.objects.create(
            patient=self.patient,
            doctor=self.doc2,
            scheduled_date=timezone.localdate(),
            queue_number=1,
            status=Appointment.Status.IN_CONSULTATION,
            chief_complaint='Checkup',
            payment_status='paid',
        )

    def test_matching_algorithm_latency_and_query_count(self):
        with self.assertNumQueries(2):
            start_time = time.time()
            results = match_and_rank_doctors(specialty='Cardiology', symptoms='chest discomfort')
            duration = time.time() - start_time

        self.assertLess(duration, 0.200, f'Matching took {duration:.4f}s, exceeding 200ms threshold.')
        self.assertGreater(len(results), 0)
        top_doctor = results[0]
        self.assertEqual(top_doctor['specialty'], 'Cardiology')
        self.assertEqual(top_doctor['availability_status'], 'available')

        doc0_entry = next(r for r in results if r['doctor_id'] == self.doc0.id)
        self.assertEqual(doc0_entry['current_queue_count'], 1)
        self.assertEqual(doc0_entry['estimated_wait_minutes'], 15)

    def test_analytics_latency_and_query_count(self):
        with self.assertNumQueries(6):
            start_time = time.time()
            analytics = get_workload_analytics()
            duration = time.time() - start_time

        self.assertLess(duration, 0.200, f'Analytics took {duration:.4f}s, exceeding 200ms threshold.')
        self.assertIn('doctor_workloads', analytics)
        self.assertIn('summary', analytics)
        self.assertEqual(analytics['summary']['active_doctors_count'], 15)

    def test_paginated_list_endpoints_and_bounded_queries(self):
        client = APIClient()
        client.force_authenticate(user=self.patient)
        match_res = client.post('/api/appointments/match/', {'specialty': 'Cardiology'}, format='json')
        self.assertEqual(match_res.status_code, 200)
        self.assertIn('results', match_res.data)
        self.assertIn('count', match_res.data)

        client.force_authenticate(user=self.doc0)
        with self.assertNumQueries(2):
            stats_res = client.get('/api/auth/doctor/stats/')
        self.assertEqual(stats_res.status_code, 200)
        self.assertEqual(stats_res.data['waiting_count'], 1)

        queue_res = client.get('/api/appointments/doctor-queue/')
        self.assertEqual(queue_res.status_code, 200)
        self.assertIn('results', queue_res.data)

        client.force_authenticate(user=self.admin)
        with self.assertNumQueries(3):
            rev_res = client.get('/api/appointments/admin-revenue/')
        self.assertEqual(rev_res.status_code, 200)
        self.assertIn('results', rev_res.data)
        self.assertEqual(rev_res.data['total_appointments_processed'], 2)
