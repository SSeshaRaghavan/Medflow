from datetime import timedelta
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.models import User
from appointments.models import Appointment
from .models import HealthVaultItem, MedicalRecord, RecordAccessLog
from .serializers import HealthVaultItemSerializer, MedicalRecordSerializer


def log_record_access(request, action, resource_type, resource_id='', target_patient_id=None):
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    ip = xff.split(',')[0].strip() if xff else request.META.get('REMOTE_ADDR')
    RecordAccessLog.objects.create(
        actor=request.user if request.user.is_authenticated else None,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        target_patient_id=target_patient_id,
        ip_address=ip or None,
    )


class MedicalRecordListView(generics.ListCreateAPIView):
    serializer_class = MedicalRecordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.PATIENT:
            return MedicalRecord.objects.filter(patient=user).select_related(
                'doctor', 'doctor__doctor_profile', 'appointment', 'patient'
            )
        elif user.role == User.Role.DOCTOR:
            patient_id = self.request.query_params.get('patient_id')
            if patient_id:
                has_care_assignment = Appointment.objects.filter(
                    doctor=user,
                    patient_id=patient_id,
                ).exists()
                if has_care_assignment:
                    log_record_access(self.request, 'list_patient_records', 'MedicalRecord', '', patient_id)
                    return MedicalRecord.objects.filter(patient_id=patient_id).select_related(
                        'doctor', 'doctor__doctor_profile', 'appointment', 'patient'
                    )
                return MedicalRecord.objects.none()
            return MedicalRecord.objects.filter(doctor=user).select_related(
                'doctor', 'doctor__doctor_profile', 'appointment', 'patient'
            )
        elif user.role == User.Role.ADMIN:
            return MedicalRecord.objects.all().select_related(
                'doctor', 'doctor__doctor_profile', 'appointment', 'patient'
            )
        return MedicalRecord.objects.none()

    def perform_create(self, serializer):
        if self.request.user.role not in (User.Role.DOCTOR, User.Role.ADMIN):
            raise PermissionDenied('Only treating practitioners can record clinical timeline entries.')
        patient_id = self.request.data.get('patient_id')
        if not patient_id:
            raise ValidationError({'patient_id': 'patient_id is required.'})
        patient = get_object_or_404(User, id=patient_id, role=User.Role.PATIENT)
        record = serializer.save(doctor=self.request.user, patient=patient)
        log_record_access(self.request, 'create_record', 'MedicalRecord', record.id, patient.id)


class MedicalRecordDetailView(generics.RetrieveAPIView):
    serializer_class = MedicalRecordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        record = generics.get_object_or_404(
            MedicalRecord.objects.select_related('doctor', 'patient', 'appointment'),
            pk=self.kwargs['pk']
        )
        user = self.request.user
        can_access = (
            user == record.patient or
            user == record.doctor or
            user.role == User.Role.ADMIN
        )

        if not can_access and user.role == User.Role.DOCTOR:
            can_access = Appointment.objects.filter(doctor=user, patient=record.patient).exists()

        if not can_access:
            raise PermissionDenied('You do not have authorization to view this medical record.')

        log_record_access(self.request, 'view_record', 'MedicalRecord', record.id, record.patient_id)
        return record


class HealthVaultListView(generics.ListCreateAPIView):
    serializer_class = HealthVaultItemSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.PATIENT:
            return HealthVaultItem.objects.filter(patient=user)
        elif user.role == User.Role.DOCTOR:
            patient_id = self.request.query_params.get('patient_id')
            if patient_id:
                has_care_rel = Appointment.objects.filter(doctor=user, patient_id=patient_id).exists()
                if not has_care_rel:
                    raise PermissionDenied('Only consulting doctors for this patient can view shared Health Vault files.')
                log_record_access(self.request, 'view_shared_vault', 'HealthVaultItem', '', patient_id)
                return HealthVaultItem.objects.filter(
                    patient_id=patient_id,
                    shared_with_doctor_until__gte=timezone.now()
                )
            return HealthVaultItem.objects.none()
        elif user.role == User.Role.ADMIN:
            return HealthVaultItem.objects.all()
        return HealthVaultItem.objects.none()

    def perform_create(self, serializer):
        item = serializer.save(patient=self.request.user)
        log_record_access(self.request, 'upload_vault_item', 'HealthVaultItem', item.id, self.request.user.id)


class HealthVaultShareToggleView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        try:
            item = HealthVaultItem.objects.get(pk=pk, patient=request.user)
            if item.shared_with_doctor_until and item.shared_with_doctor_until > timezone.now():
                item.shared_with_doctor_until = None
                is_shared = False
            else:
                item.shared_with_doctor_until = timezone.now() + timedelta(hours=24)
                is_shared = True
            item.save(update_fields=['shared_with_doctor_until'])
            log_record_access(
                request,
                'share_vault_enabled' if is_shared else 'share_vault_revoked',
                'HealthVaultItem',
                item.id,
                request.user.id,
            )
            return Response({
                'is_shared': is_shared,
                'shared_until': item.shared_with_doctor_until.isoformat() if item.shared_with_doctor_until else None,
                'message': '24-hour access granted to consulting doctors.' if is_shared else 'Doctor access revoked.'
            })
        except HealthVaultItem.DoesNotExist:
            return Response({'error': 'Health vault item not found.'}, status=status.HTTP_404_NOT_FOUND)
