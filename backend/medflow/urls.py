from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from .health import HealthCheckView
from notifications.views import PushSubscribeView
from records.doctor_patients import (
    DoctorPatientsListView,
    DoctorPatientDetailView,
    DoctorPatientVisitsView,
    PatientBloodWorkCreateView,
    VisitPrescriptionCreateView,
    VisitCompleteView,
)

urlpatterns = [
    path('health/', HealthCheckView.as_view(), name='health_check'),
    path('api/health/', HealthCheckView.as_view(), name='api_health_check'),
    path('admin/', admin.site.urls),
    path('api/auth/', include('accounts.urls')),
    path('api/accounts/', include('accounts.urls')),
    path('api/appointments/', include('appointments.urls')),
    path('api/prescriptions/', include('prescriptions.urls')),
    path('api/records/', include('records.urls')),
    path('api/notifications/', include('notifications.urls')),
    path('api/push/subscribe/', PushSubscribeView.as_view(), name='push_subscribe'),
    path('api/doctor/patients/', DoctorPatientsListView.as_view(), name='doctor_patients_list'),
    path('api/doctor/patients/<uuid:patient_id>/', DoctorPatientDetailView.as_view(), name='doctor_patient_detail'),
    path('api/doctor/patients/<uuid:patient_id>/visits/', DoctorPatientVisitsView.as_view(), name='doctor_patient_visits'),
    path('api/patients/<uuid:patient_id>/blood-work/', PatientBloodWorkCreateView.as_view(), name='patient_blood_work_create'),
    path('api/visits/<uuid:pk>/prescriptions/', VisitPrescriptionCreateView.as_view(), name='visit_prescription_create'),
    path('api/visits/<uuid:pk>/complete/', VisitCompleteView.as_view(), name='visit_complete'),
    path('api/payments/', include('payments.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
