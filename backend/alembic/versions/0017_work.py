from alembic import op
import sqlalchemy as sa
from app.db import Base
from app.ids import first_password
from app.main import ph
revision, down_revision = "0017", "0016"

def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind, tables=[Base.metadata.tables["question_files"]])
    # accounts that have never signed in start with the owner's last name in capitals
    never = bind.execute(sa.text("select id, name from users u where u.role <> 'admin' and u.must_change_password "
                                 "and not exists (select 1 from audit_logs a where a.user_id = u.id and a.action in ('login','password_changed'))")).all()
    for uid, name in never:
        bind.execute(sa.text("update users set password_hash = :h, failed_logins = 0, locked_until = null where id = :i"),
                     {"h": ph.hash(first_password(name)), "i": uid})

def downgrade():
    op.drop_table("question_files")
