# FinVoice 2.0 Security & Financial Safety

## Implemented Controls

- **Authentication**: Bcrypt password hashing (12 rounds) and signed HS256 JWT tokens with logout revocation via Redis/cache.
- **Four-Role RBAC**: `viewer < finance_analyst < finance_manager < admin` enforced on backend FastAPI dependencies (`require_roles`) — never solely in the frontend.
- **Production Configuration Guardrails (`app/core/config.py`)**: Refuses to start with `APP_ENV=production` if `SECRET_KEY` is still the default dev key or `CORS_ORIGINS` contains `*`.
- **SHA-256 Approval Binding (`app/services/approval_service.py`)**: Payment and email approvals hash `(operation_type, resource_id, payload)` with SHA-256, enforce expiration, check idempotency, and log audit events.
- **Deterministic Financial Safety**:
  - All authoritative calculations use Python `Decimal` and SQL `Numeric` columns.
  - Both absolute AND percentage tolerances are checked independently in `DeterministicValidator`.
  - Currency mismatch, sign mismatch, same-source matching, and duplicate clones are blocked deterministically.
  - Zero silent drops: every record reaches `RESOLVED`, `EXCEPTION`, or `SUPERSEDED`.
- **Prompt Injection Mitigation**: User requests and RAG policy inputs pass through `detect_prompt_injection` before agent execution.
- **Upload Validation**: File uploads are validated for UTF-8 encoding and required CSV columns (`validate-csv`) or file type/size (`MAX_UPLOAD_SIZE_MB`) for invoice OCR.
- **Secrets Hygiene**: `.env` is excluded via `.gitignore`; `GET /api/settings/status` never exposes API keys or secrets.

## Notes
FinVoice has not been formally audited for SOC 2, PCI-DSS, or ISO 27001 certification. Before regulated production use, perform independent penetration testing, enable TLS termination, rotate secrets via a secrets manager, and move document storage to encrypted object storage (e.g., S3).
