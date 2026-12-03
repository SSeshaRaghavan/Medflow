import React, { useState, useEffect } from 'react';
import { useSearchParams, useNavigate, Link } from 'react-router-dom';
import {
  CreditCard,
  ShieldCheck,
  CheckCircle2,
  Lock,
  ArrowLeft,
  Loader2,
  AlertCircle,
  RefreshCw,
  Calendar,
  Clock,
  User,
  FlaskConical
} from 'lucide-react';
import toast from 'react-hot-toast';
import { paymentApi, doctorApi } from '../../api';
import { useAuth } from '../../contexts/AuthContext';
import ThemeToggle from '../../components/ThemeToggle';

function loadRazorpayCheckoutScript() {
  return new Promise((resolve) => {
    if (window.Razorpay) {
      resolve(true);
      return;
    }
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.async = true;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

export default function PaymentPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user } = useAuth();

  const appointmentId = searchParams.get('appointment_id');
  const doctorId = searchParams.get('doctor_id');
  const dateParam = searchParams.get('date');
  const slotParam = searchParams.get('slot') || '10:00 AM';

  const [paymentState, setPaymentState] = useState('idle'); // idle | processing | verifying | success | failed
  const [errorMessage, setErrorMessage] = useState('');
  const [receiptData, setReceiptData] = useState(null);
  const [doctorInfo, setDoctorInfo] = useState(null);
  const [demoMode, setDemoMode] = useState(true);

  const consultationFee = Number(doctorInfo?.doctor_profile?.consultation_fee) || 500.00;
  const platformFee = 15.00;
  const doctorCommission = consultationFee * 0.10;
  const doctorNet = consultationFee - doctorCommission;
  const totalAmount = consultationFee + platformFee;

  useEffect(() => {
    if (doctorId) {
      doctorApi.listPublic({ id: doctorId })
        .then(({ data }) => {
          const list = data.results || data;
          if (list && list.length > 0) setDoctorInfo(list[0]);
        })
        .catch(() => {});
    }
  }, [doctorId]);

  const handlePayWithRazorpay = async () => {
    setErrorMessage('');
    setPaymentState('processing');

    try {
      const scriptLoaded = await loadRazorpayCheckoutScript();
      if (!scriptLoaded || !window.Razorpay) {
        setPaymentState('failed');
        setErrorMessage('Unable to load Razorpay Checkout script. Check your network connection and retry.');
        return;
      }

      const { data: orderData } = await paymentApi.createOrder({
        appointment_id: appointmentId || undefined,
        doctor_id: doctorId || undefined,
      });

      setDemoMode(Boolean(orderData.demo_mode || String(orderData.key_id || '').startsWith('rzp_test_')));

      const options = {
        key: orderData.key_id,
        amount: orderData.amount_paise,
        currency: orderData.currency || 'INR',
        name: 'MedFlow Telehealth',
        description: `Consultation + ₹15 Platform Fee`,
        order_id: orderData.order_id,
        prefill: {
          name: user?.full_name || `${user?.first_name || ''} ${user?.last_name || ''}`.trim(),
          email: user?.email || '',
          contact: user?.phone || '',
        },
        theme: { color: '#2563eb' },
        handler: async (response) => {
          setPaymentState('verifying');
          try {
            const { data: verified } = await paymentApi.verifyPayment({
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
            });
            setReceiptData({
              transaction_id: verified.razorpay_payment_id,
              order_id: verified.order_id,
              amount: (verified.amount_paise || orderData.amount_paise) / 100,
              timestamp: new Date().toLocaleString(),
              date: dateParam || new Date().toISOString().split('T')[0],
              slot: slotParam,
            });
            setPaymentState('success');
            toast.success('Consultation payment verified and confirmed!');
          } catch (err) {
            setPaymentState('failed');
            setErrorMessage(err.response?.data?.error || 'Signature verification failed. Please try again.');
            toast.error('Payment signature verification failed.');
          }
        },
        modal: {
          ondismiss: () => {
            setPaymentState('failed');
            setErrorMessage('Payment checkout was closed before completion. You can safely retry.');
          },
        },
      };

      const rzp = new window.Razorpay(options);
      rzp.on('payment.failed', (resp) => {
        setPaymentState('failed');
        setErrorMessage(resp?.error?.description || 'Payment authorization declined in test mode.');
        toast.error('Payment failed. Please try again.');
      });
      rzp.open();
    } catch (err) {
      setPaymentState('failed');
      setErrorMessage(
        err.response?.data?.error || 'Unable to create Razorpay order right now. Please try again.'
      );
      toast.error('Unable to initiate checkout.');
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 transition-colors py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-4xl mx-auto space-y-6">
        {demoMode && (
          <div
            role="status"
            className="p-3.5 rounded-xl bg-amber-50 dark:bg-amber-950/50 border border-amber-300 dark:border-amber-800 flex items-center justify-center gap-2 text-xs font-bold text-amber-900 dark:text-amber-200"
          >
            <FlaskConical size={16} className="shrink-0" />
            <span>DEMO MODE: test payments only — no real money will be charged.</span>
          </div>
        )}

        <div className="flex items-center justify-between">
          <Link to="/patient" className="inline-flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-400 hover:text-blue-600 dark:hover:text-blue-400 transition-colors">
            <ArrowLeft size={16} /> Return to Dashboard
          </Link>
          <div className="flex items-center gap-3">
            <ThemeToggle />
            <div className="flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-400">
              <Lock size={12} /> Razorpay Encrypted Checkout
            </div>
          </div>
        </div>

        {paymentState === 'success' ? (
          <div className="bg-white dark:bg-slate-900 p-8 sm:p-12 rounded-2xl shadow-sm border border-slate-200 dark:border-slate-800 text-center max-w-xl mx-auto">
            <div className="w-20 h-20 rounded-2xl bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 flex items-center justify-center text-emerald-600 mx-auto mb-6">
              <CheckCircle2 size={44} />
            </div>

            <h1 className="text-2xl font-black text-slate-900 dark:text-white mb-2">
              Payment Verified!
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-400 mb-6">
              Your test-mode consultation fee has been verified by the server and recorded in your account.
            </p>

            <div className="bg-slate-50 dark:bg-slate-800/60 rounded-xl p-5 text-left border border-slate-200 dark:border-slate-700 mb-6 space-y-2.5 text-xs">
              <div className="flex justify-between pb-2 border-b border-slate-200 dark:border-slate-700">
                <span className="text-slate-500 dark:text-slate-400">Payment ID:</span>
                <span className="font-mono font-bold text-slate-900 dark:text-white">{receiptData?.transaction_id}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 dark:text-slate-400">Order ID:</span>
                <span className="font-mono text-slate-800 dark:text-slate-200">{receiptData?.order_id}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 dark:text-slate-400">Scheduled Date:</span>
                <span className="font-semibold text-slate-900 dark:text-white">{receiptData?.date}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 dark:text-slate-400">Time Slot:</span>
                <span className="font-semibold text-slate-900 dark:text-white">{receiptData?.slot}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 dark:text-slate-400">Total Paid:</span>
                <span className="font-bold text-emerald-600 dark:text-emerald-400 text-sm">₹{receiptData?.amount?.toFixed(2)}</span>
              </div>
            </div>

            <button
              type="button"
              onClick={() => navigate('/patient')}
              className="btn-primary w-full py-3"
            >
              Go to My Consultations
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
            <div className="lg:col-span-7 bg-white dark:bg-slate-900 p-6 sm:p-8 rounded-2xl shadow-sm border border-slate-200 dark:border-slate-800 space-y-5">
              <div>
                <h1 className="text-xl font-bold text-slate-900 dark:text-white mb-1">
                  Consultation Payment (Razorpay Test Mode)
                </h1>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Order amounts are calculated securely by the server. Never trust client-side prices.
                </p>
              </div>

              {paymentState === 'failed' && errorMessage && (
                <div role="alert" className="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 flex items-start gap-3 text-xs text-rose-800 dark:text-rose-200">
                  <AlertCircle size={18} className="shrink-0 mt-0.5 text-rose-600 dark:text-rose-400" />
                  <div className="space-y-1">
                    <p className="font-bold">Payment Not Completed</p>
                    <p>{errorMessage}</p>
                  </div>
                </div>
              )}

              <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 space-y-2 text-xs text-slate-600 dark:text-slate-300">
                <p className="font-bold text-slate-900 dark:text-white">Test Credentials for Client Demo:</p>
                <ul className="list-disc list-inside space-y-1">
                  <li><strong>UPI Success:</strong> <code className="font-mono">success@razorpay</code></li>
                  <li><strong>UPI Failure:</strong> <code className="font-mono">failure@razorpay</code></li>
                  <li><strong>Visa Test Card:</strong> <code className="font-mono">4100 2800 0000 1007</code> (any future expiry + CVV, 4–10 digit OTP)</li>
                </ul>
              </div>

              <button
                type="button"
                onClick={handlePayWithRazorpay}
                disabled={paymentState === 'processing' || paymentState === 'verifying'}
                className="btn-primary w-full py-3.5 text-sm font-bold tracking-wide"
              >
                {(paymentState === 'processing' || paymentState === 'verifying') ? (
                  <Loader2 size={18} className="animate-spin" />
                ) : paymentState === 'failed' ? (
                  <RefreshCw size={18} />
                ) : (
                  <CreditCard size={18} />
                )}
                {paymentState === 'processing'
                  ? 'Creating Server Order…'
                  : paymentState === 'verifying'
                  ? 'Verifying Signature…'
                  : paymentState === 'failed'
                  ? `Retry Payment (₹${totalAmount.toFixed(2)})`
                  : `Pay ₹${totalAmount.toFixed(2)} with Razorpay`}
              </button>

              <div className="pt-4 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
                <span className="flex items-center gap-1">
                  <ShieldCheck size={14} className="text-emerald-500" /> Cancellation: 50% refund up to 1h prior
                </span>
                <span>Signature-Verified Checkout</span>
              </div>
            </div>

            <div className="lg:col-span-5 bg-white dark:bg-slate-900 p-6 sm:p-8 rounded-2xl shadow-sm border border-slate-200 dark:border-slate-800 space-y-6">
              <div>
                <h2 className="text-base font-bold text-slate-900 dark:text-white mb-1">
                  Transparent Consultation Breakdown
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Standardized pricing with ₹15 platform convenience fee
                </p>
              </div>

              <div className="bg-slate-50 dark:bg-slate-800/60 p-4 rounded-xl border border-slate-200/70 dark:border-slate-700/70 space-y-3">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-blue-100 dark:bg-blue-950 text-blue-600 dark:text-blue-400 flex items-center justify-center font-bold">
                    <User size={20} />
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                      {doctorInfo?.full_name || 'Dr. Medical Specialist'}
                    </h3>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {doctorInfo?.doctor_profile?.specialty || 'General Practitioner'}
                    </p>
                  </div>
                </div>

                <div className="pt-3 border-t border-slate-200 dark:border-slate-700 grid grid-cols-2 gap-2 text-xs">
                  <div className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <Calendar size={13} className="text-blue-500" />
                    <span>{dateParam || 'Today'}</span>
                  </div>
                  <div className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <Clock size={13} className="text-blue-500" />
                    <span className="font-semibold text-blue-600 dark:text-blue-400">{slotParam}</span>
                  </div>
                </div>
              </div>

              <div className="space-y-3 pt-2">
                <div className="flex justify-between text-xs text-slate-600 dark:text-slate-300">
                  <span>Specialist Consultation Fee</span>
                  <span className="font-semibold">₹{consultationFee.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-xs text-slate-600 dark:text-slate-300">
                  <span>Platform Convenience Fee</span>
                  <span className="text-blue-600 dark:text-blue-400 font-semibold">₹{platformFee.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-xs text-slate-600 dark:text-slate-300">
                  <span>Doctor Net Share (90%)</span>
                  <span className="text-emerald-600 dark:text-emerald-400 font-semibold">₹{doctorNet.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-xs text-slate-600 dark:text-slate-300">
                  <span>Verified SHA-256 Digital Rx</span>
                  <span className="text-emerald-600 dark:text-emerald-400 font-semibold">Included</span>
                </div>

                <div className="pt-4 border-t border-slate-200 dark:border-slate-700 flex justify-between items-center text-sm font-extrabold text-slate-900 dark:text-white">
                  <span>Total Payable Amount</span>
                  <span className="text-xl text-blue-600 dark:text-blue-400">₹{totalAmount.toFixed(2)}</span>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
