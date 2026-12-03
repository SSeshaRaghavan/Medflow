from django.urls import path
from . import views

urlpatterns = [
    path('orders/', views.CreateOrderView.as_view(), name='razorpay_create_order'),
    path('verify/', views.VerifyPaymentView.as_view(), name='razorpay_verify_payment'),
    path('webhook/', views.RazorpayWebhookView.as_view(), name='razorpay_webhook'),
]
