from alembic import op
import sqlalchemy as sa
revision, down_revision = "0001", None
C, I, S, B, D = sa.Column, sa.Integer, sa.String, sa.Boolean, sa.DateTime

def upgrade():
    op.create_table("users", C("id", I, primary_key=True), C("email", S(255), nullable=False, unique=True),
        C("name", S(150), nullable=False), C("role", S(10), nullable=False), C("password_hash", S(255), nullable=False),
        C("active", B, nullable=False), C("must_change_password", B, nullable=False),
        C("failed_logins", I, nullable=False), C("locked_until", D),
        sa.CheckConstraint("role in ('admin','hod','lecturer','student')"))
    op.create_table("sessions", C("token_hash", S(64), primary_key=True),
        C("user_id", I, sa.ForeignKey("users.id"), nullable=False, index=True), C("expires_at", D, nullable=False))
    op.create_table("audit_logs", C("id", I, primary_key=True), C("user_id", I, sa.ForeignKey("users.id")),
        C("action", S(50), nullable=False), C("record", S(100), nullable=False), C("at", D, nullable=False))

def downgrade():
    for t in ("audit_logs", "sessions", "users"):
        op.drop_table(t)
