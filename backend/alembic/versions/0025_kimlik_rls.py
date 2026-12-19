"""kimlik tablolari icin RLS: users, roles, user_roles, mfa_kurtarma_kodlari, email_tokenlari, musavir_firmalar

Tenant bagli satirlar app.tenant_id ile; tenant bilinmeden yapilan token/davet
akislari islem-yerel GUC (hash ya da kullanici/musavir kimligi) ile acilir.
musavirler ve tenants global tablolardir, RLS uygulanmaz.

Revision ID: 0025_kimlik_rls
Revises: 0024_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

from alembic import op

from app.core.rls import TENANT_EXPR, disable_rls_sql, enable_rls_sql

revision = "0025_kimlik_rls"
down_revision = "0024_merge"
branch_labels = None
depends_on = None

EMAIL_TOKEN_HASH = "NULLIF(current_setting('app.email_token_hash', true), '')"
EMAIL_SUBJECT_USER = "NULLIF(current_setting('app.email_subject_user_id', true), '')::uuid"
MUSAVIR_ID = "NULLIF(current_setting('app.musavir_id', true), '')::uuid"
MUSAVIR_DAVET_HASH = "NULLIF(current_setting('app.musavir_davet_kod_hash', true), '')"

POLICY = "tenant_isolation"

USERS_USING = f"tenant_id = {TENANT_EXPR} OR (id = {EMAIL_SUBJECT_USER} AND kimlik_token_bagli(id))"
USER_ROLES_USING = "EXISTS (SELECT 1 FROM users u WHERE u.id = user_roles.user_id)"
USER_ROLES_CHECK = (
    "EXISTS (SELECT 1 FROM users u JOIN roles r ON r.tenant_id = u.tenant_id "
    "WHERE u.id = user_roles.user_id AND r.id = user_roles.role_id)"
)
MFA_USING = (
    "(subject_kind = 'user' AND EXISTS (SELECT 1 FROM users u WHERE u.id = mfa_kurtarma_kodlari.subject_id)) "
    f"OR (subject_kind = 'musavir' AND subject_id = {MUSAVIR_ID})"
)
ETOKEN_USING = (
    f"token_hash = {EMAIL_TOKEN_HASH} "
    "OR (subject_kind = 'user' AND EXISTS (SELECT 1 FROM users u WHERE u.id = email_tokenlari.subject_id)) "
    f"OR (subject_kind = 'musavir' AND subject_id = {MUSAVIR_ID})"
)
FIRMA_USING = (
    f"tenant_id = {TENANT_EXPR} OR musavir_id = {MUSAVIR_ID} OR kod_hash = {MUSAVIR_DAVET_HASH}"
)
FIRMA_CHECK = f"tenant_id = {TENANT_EXPR} OR musavir_id = {MUSAVIR_ID}"


def _policy(table: str, using: str, check: str) -> list[str]:
    return [
        f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
        f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY",
        f"DROP POLICY IF EXISTS {POLICY} ON {table}",
        f"CREATE POLICY {POLICY} ON {table} USING ({using}) WITH CHECK ({check})",
    ]


TOKEN_BAGLI_FN = """
CREATE OR REPLACE FUNCTION kimlik_token_bagli(p_subject uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT EXISTS (
        SELECT 1 FROM email_tokenlari t
        WHERE t.subject_kind = 'user'
          AND t.subject_id = p_subject
          AND t.token_hash = NULLIF(current_setting('app.email_token_hash', true), '')
    )
$$
"""


def upgrade() -> None:
    op.execute(TOKEN_BAGLI_FN)
    op.execute("REVOKE ALL ON FUNCTION kimlik_token_bagli(uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION kimlik_token_bagli(uuid) TO app_rw")
    for stmt in enable_rls_sql("roles"):
        op.execute(stmt)
    for stmt in _policy("users", USERS_USING, USERS_USING):
        op.execute(stmt)
    for stmt in _policy("user_roles", USER_ROLES_USING, USER_ROLES_CHECK):
        op.execute(stmt)
    for stmt in _policy("mfa_kurtarma_kodlari", MFA_USING, MFA_USING):
        op.execute(stmt)
    for stmt in _policy("email_tokenlari", ETOKEN_USING, ETOKEN_USING):
        op.execute(stmt)
    for stmt in _policy("musavir_firmalar", FIRMA_USING, FIRMA_CHECK):
        op.execute(stmt)


def downgrade() -> None:
    for table in ("musavir_firmalar", "email_tokenlari", "mfa_kurtarma_kodlari", "user_roles", "users", "roles"):
        for stmt in disable_rls_sql(table):
            op.execute(stmt)
    op.execute("DROP FUNCTION IF EXISTS kimlik_token_bagli(uuid)")
