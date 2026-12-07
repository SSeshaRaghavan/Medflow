import React, { useState, useEffect, useCallback } from 'react';
import { useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import {
  User,
  Phone,
  Mail,
  HeartPulse,
  FileText,
  FlaskConical,
  Calendar,
  CheckCircle2,
  Plus,
  Loader2,
  Upload,
  ExternalLink
} from 'lucide-react';
import { doctorPatientsApi } from '../../api';
import BackButton from '../../components/BackButton';
import ThemeToggle from '../../components/ThemeToggle';
import NotificationBell from '../../components/NotificationBell';

export default function DoctorPatientDetailPage() {
  const { patientId } = useParams();
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState(null);

  const [rxForm, setRxForm] = useState({
    visitId: '',
    diagnosis: '',
    medicine_name: '',
    dosage: '1 Tablet',
    frequency: '1-0-1',
    duration: '5 days',
    instructions: 'After food',
    notes: '',
  });
  const [savingRx, setSavingRx] = useState(false);

  const [bwForm, setBwForm] = useState({
    test_name: '',
    value: '',
    unit: '',
    reference_range: '',
    tested_on: new Date().toISOString().slice(0, 10),
    report_file: null,
  });
  const [savingBw, setSavingBw] = useState(false);

  const loadDetail = useCallback(async () => {
    try {
      setLoading(true);
      const res = await doctorPatientsApi.detail(patientId);
      setData(res.data);
      const activeVisit = (res.data.visits || []).find((v) => v.status !== 'completed' && v.status !== 'cancelled');
      if (activeVisit) {
        setRxForm((prev) => ({ ...prev, visitId: activeVisit.id, diagnosis: activeVisit.complaint || '' }));
      } else if (res.data.visits?.length > 0) {
        setRxForm((prev) => ({ ...prev, visitId: res.data.visits[0].id }));
      }
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Unable to load patient details.');
    } finally {
      setLoading(false);
    }
  }, [patientId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleAddPrescription = async (e) => {
    e.preventDefault();
    if (!rxForm.visitId) {
      toast.error('Select a visit first.');
      return;
    }
    try {
      setSavingRx(true);
      await doctorPatientsApi.addVisitPrescription(rxForm.visitId, {
        diagnosis: rxForm.diagnosis,
        medicine_name: rxForm.medicine_name,
        dosage: rxForm.dosage,
        frequency: rxForm.frequency,
        duration: rxForm.duration,
        instructions: rxForm.instructions,
        notes: rxForm.notes,
      });
      toast.success('Prescription saved for visit.');
      setRxForm((prev) => ({ ...prev, medicine_name: '', notes: '' }));
      loadDetail();
    } catch (err) {
      toast.error(err.response?.data?.error || 'Failed to save prescription.');
    } finally {
      setSavingRx(false);
    }
  };

  const handleAddBloodWork = async (e) => {
    e.preventDefault();
    try {
      setSavingBw(true);
      const fd = new FormData();
      fd.append('test_name', bwForm.test_name);
      fd.append('value', bwForm.value);
      fd.append('unit', bwForm.unit);
      fd.append('reference_range', bwForm.reference_range);
      fd.append('tested_on', bwForm.tested_on);
      if (bwForm.report_file) {
        fd.append('report_file', bwForm.report_file);
      }
      await doctorPatientsApi.addBloodWork(patientId, fd);
      toast.success('Blood work added.');
      setBwForm({
        test_name: '',
        value: '',
        unit: '',
        reference_range: '',
        tested_on: new Date().toISOString().slice(0, 10),
        report_file: null,
      });
      loadDetail();
    } catch (err) {
      toast.error(err.response?.data?.error || 'Failed to add blood work.');
    } finally {
      setSavingBw(false);
    }
  };

  const handleCompleteVisit = async (visitId) => {
    try {
      await doctorPatientsApi.completeVisit(visitId);
      toast.success('Visit marked as completed.');
      loadDetail();
    } catch {
      toast.error('Failed to complete visit.');
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-950 flex items-center justify-center">
        <Loader2 className="animate-spin text-emerald-600" size={32} />
      </div>
    );
  }

  if (!data) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-950 p-6">
        <BackButton label="Back to My Patients" />
        <p className="mt-6 text-sm text-slate-600 dark:text-slate-300">Patient record unavailable or unauthorized.</p>
      </div>
    );
  }

  const { patient, visits, prescriptions, blood_work: bloodWork } = data;

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <header className="bg-white/90 dark:bg-slate-900/90 backdrop-blur border-b border-slate-200 dark:border-slate-800 sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <BackButton label="My Patients" />
            <div>
              <h1 className="font-bold text-base sm:text-lg text-slate-900 dark:text-white">{patient.full_name}</h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {patient.age ? `${patient.age} yrs` : 'Age unset'} • {patient.gender || 'Gender unset'} • Blood Group: {patient.blood_group || 'N/A'}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <NotificationBell />
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-6">
        {/* Patient Details Card */}
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-sm">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-4 flex items-center gap-2">
            <User size={16} className="text-emerald-600" /> Patient Details
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
            <div>
              <span className="text-slate-500 dark:text-slate-400 flex items-center gap-1"><Phone size={12} /> Contact</span>
              <p className="font-semibold mt-0.5">{patient.phone || 'Not provided'}</p>
            </div>
            <div>
              <span className="text-slate-500 dark:text-slate-400 flex items-center gap-1"><Mail size={12} /> Email</span>
              <p className="font-semibold mt-0.5">{patient.email}</p>
            </div>
            <div>
              <span className="text-slate-500 dark:text-slate-400 flex items-center gap-1"><HeartPulse size={12} /> Allergies</span>
              <p className="font-semibold mt-0.5 text-rose-600 dark:text-rose-400">{patient.allergies || 'None reported'}</p>
            </div>
            <div>
              <span className="text-slate-500 dark:text-slate-400">Emergency Contact</span>
              <p className="font-semibold mt-0.5">
                {patient.emergency_contact_name || 'N/A'} {patient.emergency_contact_phone ? `(${patient.emergency_contact_phone})` : ''}
              </p>
            </div>
          </div>
          {patient.chronic_conditions && (
            <div className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 text-xs">
              <span className="text-slate-500 dark:text-slate-400">Chronic Conditions: </span>
              <span className="font-semibold">{patient.chronic_conditions}</span>
            </div>
          )}
        </section>

        {/* Visit History & Complaints */}
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-sm space-y-4">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-2">
            <Calendar size={16} className="text-blue-600" /> Visit History &amp; Complaints ({visits.length})
          </h2>
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {visits.map((v) => (
              <div key={v.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="space-y-1 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold text-slate-900 dark:text-white">{v.scheduled_date} {v.time_slot || ''}</span>
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300">
                      {v.triage_level}
                    </span>
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 capitalize">
                      {v.status.replace('_', ' ')}
                    </span>
                  </div>
                  <p className="text-slate-600 dark:text-slate-300"><strong>Complaint:</strong> {v.complaint}</p>
                </div>
                {v.status !== 'completed' && v.status !== 'cancelled' && (
                  <button
                    type="button"
                    onClick={() => handleCompleteVisit(v.id)}
                    className="btn-secondary text-xs py-1.5 px-3 shrink-0"
                  >
                    <CheckCircle2 size={14} /> Mark Completed
                  </button>
                )}
              </div>
            ))}
          </div>
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Prescriptions */}
          <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-sm space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-2">
              <FileText size={16} className="text-emerald-600" /> Prescriptions ({prescriptions.length})
            </h2>

            <form onSubmit={handleAddPrescription} className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 space-y-3 text-xs">
              <p className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1"><Plus size={14} /> Add Prescription for Visit</p>
              <select
                className="input text-xs py-1.5"
                value={rxForm.visitId}
                onChange={(e) => setRxForm({ ...rxForm, visitId: e.target.value })}
              >
                {visits.map((v) => (
                  <option key={v.id} value={v.id}>{v.scheduled_date} — {v.complaint.slice(0, 40)}</option>
                ))}
              </select>
              <input
                type="text"
                required
                placeholder="Medicine name (e.g. Paracetamol 650mg)"
                className="input text-xs py-1.5"
                value={rxForm.medicine_name}
                onChange={(e) => setRxForm({ ...rxForm, medicine_name: e.target.value })}
              />
              <div className="grid grid-cols-3 gap-2">
                <input type="text" placeholder="Dosage" className="input text-xs py-1.5" value={rxForm.dosage} onChange={(e) => setRxForm({ ...rxForm, dosage: e.target.value })} />
                <input type="text" placeholder="Freq (1-0-1)" className="input text-xs py-1.5" value={rxForm.frequency} onChange={(e) => setRxForm({ ...rxForm, frequency: e.target.value })} />
                <input type="text" placeholder="Duration" className="input text-xs py-1.5" value={rxForm.duration} onChange={(e) => setRxForm({ ...rxForm, duration: e.target.value })} />
              </div>
              <button type="submit" disabled={savingRx} className="btn-primary text-xs py-2 w-full">
                {savingRx ? 'Saving…' : 'Save Prescription'}
              </button>
            </form>

            <div className="space-y-3">
              {prescriptions.map((rx) => (
                <div key={rx.id} className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 text-xs space-y-1">
                  <div className="flex justify-between font-bold">
                    <span>{rx.diagnosis}</span>
                    <span className="text-slate-400">{new Date(rx.created_at).toLocaleDateString()}</span>
                  </div>
                  {(rx.items || []).map((item, idx) => (
                    <p key={idx} className="text-slate-600 dark:text-slate-300">
                      • {item.medication_name} ({item.dosage}, {item.frequency}, {item.duration})
                    </p>
                  ))}
                </div>
              ))}
            </div>
          </section>

          {/* Blood Work */}
          <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-sm space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-2">
              <FlaskConical size={16} className="text-purple-600" /> Blood Work ({bloodWork.length})
            </h2>

            <form onSubmit={handleAddBloodWork} className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 space-y-3 text-xs">
              <p className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1"><Plus size={14} /> Add Blood Work Result</p>
              <div className="grid grid-cols-2 gap-2">
                <input type="text" required placeholder="Test name (e.g. HbA1c)" className="input text-xs py-1.5" value={bwForm.test_name} onChange={(e) => setBwForm({ ...bwForm, test_name: e.target.value })} />
                <input type="text" required placeholder="Value (e.g. 5.8)" className="input text-xs py-1.5" value={bwForm.value} onChange={(e) => setBwForm({ ...bwForm, value: e.target.value })} />
              </div>
              <div className="grid grid-cols-3 gap-2">
                <input type="text" placeholder="Unit (%)" className="input text-xs py-1.5" value={bwForm.unit} onChange={(e) => setBwForm({ ...bwForm, unit: e.target.value })} />
                <input type="text" placeholder="Ref range" className="input text-xs py-1.5" value={bwForm.reference_range} onChange={(e) => setBwForm({ ...bwForm, reference_range: e.target.value })} />
                <input type="date" className="input text-xs py-1.5" value={bwForm.tested_on} onChange={(e) => setBwForm({ ...bwForm, tested_on: e.target.value })} />
              </div>
              <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer">
                <Upload size={14} />
                <span>{bwForm.report_file ? bwForm.report_file.name : 'Upload PDF or image report (optional, max 5MB)'}</span>
                <input
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg,.webp"
                  className="hidden"
                  onChange={(e) => setBwForm({ ...bwForm, report_file: e.target.files?.[0] || null })}
                />
              </label>
              <button type="submit" disabled={savingBw} className="btn-primary text-xs py-2 w-full">
                {savingBw ? 'Uploading…' : 'Add Blood Work'}
              </button>
            </form>

            <div className="space-y-2">
              {bloodWork.map((bw) => (
                <div key={bw.id} className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 text-xs flex items-center justify-between">
                  <div>
                    <p className="font-bold">{bw.test_name}: {bw.value} {bw.unit}</p>
                    <p className="text-slate-500 dark:text-slate-400">Ref: {bw.reference_range || 'N/A'} • {bw.tested_on}</p>
                  </div>
                  {bw.report_url && (
                    <a href={bw.report_url} target="_blank" rel="noreferrer" className="text-blue-600 dark:text-blue-400 flex items-center gap-1 font-semibold">
                      Report <ExternalLink size={12} />
                    </a>
                  )}
                </div>
              ))}
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
