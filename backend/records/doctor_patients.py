import os
from datetime import date
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.models import User
from accounts.permissions import IsDoctor
from appointments.models import Appointment
from prescriptions.models import Prescription, PrescriptionItem
from prescriptions.serializers import PrescriptionSerializer
from .models import BloodWork
from .views import log_record_access

ALLOWED_REPORT_EXTS = {'.pdf', '.png', '.jpg', '.jpeg', '.webp'}
MAX_REPORT_BYTES = 5 * 1024 * 1024


def _assert_doctor_assigned(doctor_user, patient_id):
    has_visit = Appointment.objects.filter(doctor=doctor_user, patient_id=patient_id).exists()
    if not has_visit:
        raise PermissionDenied('You do not have access to this patient.')


def _calculate_age(dob):
    if not dob:
        return None
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _serialize_visit(appt):
    triage_level = 'Urgent (SOS)' if appt.is_sos else ('Follow-Up' if appt.is_follow_up else 'Standard')
    rx = getattr(appt, 'prescription', None)
    return {
        'id': str(appt.id),
        'scheduled_date': str(appt.scheduled_date),
        'time_slot': appt.time_slot,
        'status': appt.status,
        'complaint': appt.chief_complaint,
        'triage_level': triage_level,
        'notes': appt.notes,
        'queue_number': appt.queue_number,
        'prescription_id': str(rx.id) if rx else None,
        'created_at': appt.created_at.isoformat(),
    }


def _serialize_blood_work(item):
    return {
        'id': str(item.id),
        'test_name': item.test_name,
        'value': item.value,
        'unit': item.unit,
        'reference_range': item.reference_range,
        'tested_on': str(item.tested_on),
        'report_url': item.report_file.url if item.report_file else None,
        'created_at': item.created_at.isoformat(),
    }


class DoctorPatientsListView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsDoctor]

    def get(self, request):
        status_filter = (request.query_params.get('status') or 'upcoming').strip().lower()
        search = (request.query_params.get('search') or '').strip()
        date_from = request.query_params.get('date_from')
        date_to = request.query_params.get('date_to')

        upcoming_statuses = [
            Appointment.Status.REQUEST_RECEIVED,
            Appointment.Status.WAITING,
            Appointment.Status.IN_CONSULTATION,
        ]
        treated_statuses = [Appointment.Status.COMPLETED]

        qs = (
            Appointment.objects.filter(doctor=request.user)
            .select_related('patient', 'patient__patient_profile')
            .order_by('-scheduled_date', '-created_at')
        )

        if status_filter == 'treated':
            qs = qs.filter(status__in=treated_statuses)
        elif status_filter == 'upcoming':
            qs = qs.filter(status__in=upcoming_statuses)

        if date_from:
            qs = qs.filter(scheduled_date__gte=date_from)
        if date_to:
            qs = qs.filter(scheduled_date__lte=date_to)

        if search:
            qs = qs.filter(
                Q(patient__first_name__icontains=search)
                | Q(patient__last_name__icontains=search)
                | Q(patient__email__icontains=search)
                | Q(patient__id__icontains=search)
            )

        seen_patients = {}
        for appt in qs:
            pid = str(appt.patient_id)
            if pid in seen_patients:
                continue
            prof = getattr(appt.patient, 'patient_profile', None)
            seen_patients[pid] = {
                'patient_id': pid,
                'full_name': appt.patient.get_full_name(),
                'email': appt.patient.email,
                'age': _calculate_age(prof.date_of_birth) if prof else None,
                'gender': prof.gender if prof else '',
                'blood_group': prof.blood_group if prof else '',
                'main_complaint': appt.chief_complaint,
                'visit_date': str(appt.scheduled_date),
                'time_slot': appt.time_slot,
                'latest_status': appt.status,
                'latest_visit_id': str(appt.id),
                'triage_level': 'Urgent (SOS)' if appt.is_sos else ('Follow-Up' if appt.is_follow_up else 'Standard'),
            }

        results = list(seen_patients.values())
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(results, request, view=self)
        if page is not None:
            return paginator.get_paginated_response(page)
        return Response({'results': results})


class DoctorPatientDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsDoctor]

    def get(self, request, patient_id):
        _assert_doctor_assigned(request.user, patient_id)
        patient = get_object_or_404(
            User.objects.select_related('patient_profile'),
            pk=patient_id,
            role=User.Role.PATIENT,
        )
        log_record_access(request, 'view_patient_detail', 'User', patient.id, patient.id)

        prof = getattr(patient, 'patient_profile', None)
        visits = (
            Appointment.objects.filter(doctor=request.user, patient=patient)
            .select_related('prescription')
            .order_by('-scheduled_date', '-created_at')
        )
        prescriptions = (
            Prescription.objects.filter(doctor=request.user, patient=patient)
            .prefetch_related('items')
            .select_related('doctor', 'doctor__doctor_profile')
            .order_by('-created_at')
        )
        blood_work = BloodWork.objects.filter(patient=patient).order_by('-tested_on', '-created_at')

        return Response({
            'patient': {
                'id': str(patient.id),
                'full_name': patient.get_full_name(),
                'email': patient.email,
                'phone': patient.phone,
                'age': _calculate_age(prof.date_of_birth) if prof else None,
                'date_of_birth': str(prof.date_of_birth) if prof and prof.date_of_birth else None,
                'gender': prof.gender if prof else '',
                'blood_group': prof.blood_group if prof else '',
                'allergies': prof.allergies if prof else '',
                'chronic_conditions': prof.chronic_conditions if prof else '',
                'emergency_contact_name': prof.emergency_contact_name if prof else '',
                'emergency_contact_phone': prof.emergency_contact_phone if prof else '',
            },
            'visits': [_serialize_visit(v) for v in visits],
            'prescriptions': PrescriptionSerializer(prescriptions, many=True, context={'request': request}).data,
            'blood_work': [_serialize_blood_work(b) for b in blood_work],
        })


class DoctorPatientVisitsView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsDoctor]

    def get(self, request, patient_id):
        _assert_doctor_assigned(request.user, patient_id)
        visits = (
            Appointment.objects.filter(doctor=request.user, patient_id=patient_id)
            .select_related('prescription')
            .order_by('-scheduled_date', '-created_at')
        )
        return Response({'results': [_serialize_visit(v) for v in visits]})


class PatientBloodWorkCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsDoctor]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, patient_id):
        _assert_doctor_assigned(request.user, patient_id)
        patient = get_object_or_404(User, pk=patient_id, role=User.Role.PATIENT)

        test_name = (request.data.get('test_name') or '').strip()
        value = (request.data.get('value') or '').strip()
        if not test_name or not value:
            return Response(
                {'error': 'test_name and value are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        report_file = request.FILES.get('report_file')
        if report_file:
            ext = os.path.splitext(report_file.name)[1].lower()
            if ext not in ALLOWED_REPORT_EXTS:
                return Response(
                    {'error': 'Only PDF or image files (.pdf, .png, .jpg, .jpeg, .webp) are allowed.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if report_file.size > MAX_REPORT_BYTES:
                return Response(
                    {'error': 'Uploaded report exceeds the 5 MB size limit.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        visit_id = request.data.get('visit_id') or None
        visit = None
        if visit_id:
            visit = get_object_or_404(Appointment, pk=visit_id, doctor=request.user, patient=patient)

        tested_on = request.data.get('tested_on') or str(timezone.localdate())
        bw = BloodWork.objects.create(
            patient=patient,
            doctor=request.user,
            appointment=visit,
            test_name=test_name,
            value=value,
            unit=(request.data.get('unit') or '').strip(),
            reference_range=(request.data.get('reference_range') or '').strip(),
            report_file=report_file,
            tested_on=tested_on,
        )
        log_record_access(request, 'create_blood_work', 'BloodWork', bw.id, patient.id)
        return Response(_serialize_blood_work(bw), status=status.HTTP_201_CREATED)


class VisitPrescriptionCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsDoctor]

    @transaction.atomic
    def post(self, request, pk):
        visit = get_object_or_404(Appointment, pk=pk, doctor=request.user)
        diagnosis = (request.data.get('diagnosis') or '').strip() or visit.chief_complaint
        notes = (request.data.get('notes') or '').strip()
        items_data = request.data.get('items') or []

        if not items_data and request.data.get('medicine_name'):
            items_data = [{
                'medication_name': request.data.get('medicine_name'),
                'dosage': request.data.get('dosage', '1 Tablet'),
                'frequency': request.data.get('frequency', '1-0-1'),
                'duration': request.data.get('duration', '5 days'),
                'instructions': request.data.get('instructions', ''),
                'quantity': int(request.data.get('quantity', 1) or 1),
            }]

        if not items_data:
            return Response({'error': 'At least one medication item is required.'}, status=status.HTTP_400_BAD_REQUEST)

        rx, _ = Prescription.objects.update_or_create(
            appointment=visit,
            defaults={
                'doctor': request.user,
                'patient': visit.patient,
                'diagnosis': diagnosis,
                'notes': notes,
                'status': Prescription.Status.FINALIZED,
                'finalized_at': timezone.now(),
            },
        )
        rx.items.all().delete()
        for item in items_data:
            PrescriptionItem.objects.create(
                prescription=rx,
                medication_name=item.get('medication_name') or item.get('medicine_name', ''),
                dosage=item.get('dosage', ''),
                frequency=item.get('frequency', ''),
                duration=item.get('duration', ''),
                instructions=item.get('instructions', ''),
                quantity=int(item.get('quantity', 1) or 1),
            )

        log_record_access(request, 'create_visit_rx', 'Prescription', rx.id, visit.patient_id)
        return Response(PrescriptionSerializer(rx, context={'request': request}).data, status=status.HTTP_201_CREATED)


class VisitCompleteView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsDoctor]

    @transaction.atomic
    def patch(self, request, pk):
        visit = get_object_or_404(Appointment.objects.select_for_update(), pk=pk, doctor=request.user)
        visit.status = Appointment.Status.COMPLETED
        visit.consultation_ended_at = timezone.now()
        if 'notes' in request.data:
            visit.notes = request.data['notes']
        visit.save(update_fields=['status', 'consultation_ended_at', 'notes', 'updated_at'])
        return Response({'id': str(visit.id), 'status': visit.status})
