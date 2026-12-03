# MedFlow Backend Performance & Query Optimization Report (Phase 3)

## Before / After Query Count Measurements

Measured on a 15-doctor dataset using `django.test.utils.CaptureQueriesContext`:

| Endpoint / Operation | Before (Queries) | After (Queries) | Notes |
|---|---:|---:|---|
| `POST /api/appointments/match/` (`match_and_rank_doctors`, 15 doctors) | **31** (`2N + 1`) | **2** (constant) | Grouped `Appointment` counts per `doctor_id`; scoring/ranking output unchanged; paginated via `PageNumberPagination`. |
| `GET /api/appointments/analytics/` (`get_workload_analytics`, 15 doctors) | **97** (`~6N + M + 4`) | **6** (constant, **0 on 30s cache hit**) | Replaced per-doctor & per-specialty loops with bulk SQL `Count`/`Q` aggregations + LocMemCache (30s TTL). |
| `GET /api/appointments/admin-revenue/` (`AdminRevenueAnalyticsView`) | Full-table Python loops + slice | **3** (SQL `Sum`/`Count` + paginated page) | Eliminated loading all paid rows into Python memory; paginated recent transactions. |
| `GET /api/auth/doctor/stats/` (`DoctorWorkspaceStatsView`) | **5** (`1` profile + `4` `.count()`) | **2** (`1` profile + `1` aggregate) | Collapsed 4 sequential `.count()` queries into one conditional `Count` aggregate. |
| `GET /api/auth/admin/stats/` (`AdminStatsView`) | **6** sequential `.count()` | **3** (0 on 30s cache hit) | Conditional aggregates + 30s cache. |

## Database Indexes Added (via Migrations)

* **`accounts.0003`**: `user_role_active_idx` (`role`, `is_active`), `doc_specialty_idx` (`specialty`), `doc_avail_status_idx` (`availability_status`), `doc_match_flags_idx` (`is_verified`, `is_accepting_patients`, `is_vacation_mode`) — speeds up doctor matching & admin verification filters.
* **`appointments.0005`**: `appt_payment_status_idx`, `appt_created_at_idx`, `appt_doc_date_status_idx` (`doctor`, `scheduled_date`, `status`), `chat_appt_created_idx` (`appointment`, `created_at`) — speeds up queue counts, chat history ordering, and revenue aggregations.
* **`records.0003`**: `medrec_pat_created_idx` (`patient`, `-created_at`), `vault_pat_shared_idx` (`patient`, `shared_with_doctor_until`) — speeds up patient timelines & shared vault queries.
* **`prescriptions.0002`**: `rx_pat_created_idx`, `rx_doc_created_idx` — speeds up patient & doctor prescription lists.
* **`notifications.0002`**: `notif_recip_read_idx` (`recipient`, `is_read`, `-created_at`) — speeds up unread badge & notification feed queries.

## Pagination Coverage
All list endpoints now return bounded pages (`PAGE_SIZE = 20`): `/api/appointments/match/`, `/api/appointments/doctor-queue/`, `/api/appointments/<id>/chat/`, `/api/appointments/admin-revenue/`, `/api/appointments/my/`, `/api/auth/doctors/`, `/api/auth/admin/users/`, `/api/auth/admin/doctors/`, `/api/prescriptions/`, `/api/records/`, `/api/records/vault/`, and `/api/notifications/`.
