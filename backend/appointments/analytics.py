from collections import defaultdict
from django.db.models import Count, Q
from django.utils import timezone
from accounts.models import User, DoctorProfile
from .models import Appointment


def get_workload_analytics():
    today = timezone.localdate()

    doctors = list(
        User.objects.filter(role=User.Role.DOCTOR, is_active=True)
        .select_related('doctor_profile')
    )

    today_stats_by_doc = {
        row['doctor_id']: row
        for row in Appointment.objects.filter(scheduled_date=today)
        .values('doctor_id')
        .annotate(
            today_total=Count('id'),
            today_completed=Count('id', filter=Q(status=Appointment.Status.COMPLETED)),
            today_waiting=Count('id', filter=Q(status=Appointment.Status.WAITING)),
            today_in_consult=Count('id', filter=Q(status=Appointment.Status.IN_CONSULTATION)),
            today_cancelled=Count('id', filter=Q(status=Appointment.Status.CANCELLED)),
        )
    }

    durations_by_doc = defaultdict(list)
    completed_rows = Appointment.objects.filter(
        scheduled_date=today,
        status=Appointment.Status.COMPLETED,
        consultation_started_at__isnull=False,
        consultation_ended_at__isnull=False,
    ).values_list('doctor_id', 'consultation_started_at', 'consultation_ended_at')

    for doc_id, started_at, ended_at in completed_rows:
        diff = (ended_at - started_at).total_seconds() / 60.0
        if 1 <= diff <= 180:
            durations_by_doc[doc_id].append(diff)

    doctor_workloads = []
    for doc in doctors:
        prof = getattr(doc, 'doctor_profile', None)
        if not prof:
            continue
        row = today_stats_by_doc.get(doc.id, {})
        today_total = row.get('today_total', 0)
        today_completed = row.get('today_completed', 0)
        today_waiting = row.get('today_waiting', 0)
        today_in_consult = row.get('today_in_consult', 0)
        today_cancelled = row.get('today_cancelled', 0)

        completed_durations = durations_by_doc.get(doc.id, [])
        avg_duration = (
            round(sum(completed_durations) / len(completed_durations), 1)
            if completed_durations
            else prof.avg_consultation_minutes
        )

        active_count = today_waiting + today_in_consult
        utilization_rate = round((active_count / max(prof.max_queue_size, 1)) * 100.0, 1)
        predictive_wait_time = int(active_count * avg_duration)

        doctor_workloads.append({
            'doctor_id': str(doc.id),
            'full_name': doc.get_full_name(),
            'specialty': prof.specialty,
            'clinic_name': prof.clinic_name or 'Clinic Practice',
            'availability_status': prof.availability_status,
            'max_queue_size': prof.max_queue_size,
            'today_total': today_total,
            'today_completed': today_completed,
            'today_waiting': today_waiting,
            'today_cancelled': today_cancelled,
            'utilization_rate': min(utilization_rate, 100.0),
            'avg_consultation_minutes': avg_duration,
            'predictive_wait_time_minutes': predictive_wait_time,
            'is_accepting_patients': prof.is_accepting_patients,
        })

    spec_appt_map = {
        row['doctor__doctor_profile__specialty']: row['appt_count']
        for row in Appointment.objects.values('doctor__doctor_profile__specialty').annotate(
            appt_count=Count('id')
        )
    }

    specialty_distribution = {}
    for item in DoctorProfile.objects.values('specialty').annotate(doctor_count=Count('id')):
        spec = item['specialty']
        specialty_distribution[spec] = {
            'doctor_count': item['doctor_count'],
            'appointment_count': spec_appt_map.get(spec, 0),
        }

    totals = Appointment.objects.aggregate(
        total=Count('id'),
        completed=Count('id', filter=Q(status=Appointment.Status.COMPLETED)),
        cancelled=Count('id', filter=Q(status=Appointment.Status.CANCELLED)),
    )
    total_platform_appts = totals['total'] or 0
    completed_platform_appts = totals['completed'] or 0
    cancelled_platform_appts = totals['cancelled'] or 0

    completion_rate = round((completed_platform_appts / max(total_platform_appts, 1)) * 100.0, 1)
    cancellation_rate = round((cancelled_platform_appts / max(total_platform_appts, 1)) * 100.0, 1)

    return {
        'doctor_workloads': doctor_workloads,
        'specialty_distribution': specialty_distribution,
        'summary': {
            'total_appointments': total_platform_appts,
            'completed_appointments': completed_platform_appts,
            'cancelled_appointments': cancelled_platform_appts,
            'completion_rate_percent': completion_rate,
            'cancellation_rate_percent': cancellation_rate,
            'active_doctors_count': len(doctor_workloads),
        },
    }
