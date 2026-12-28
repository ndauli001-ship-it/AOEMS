from alembic import op
from app.db import Base
revision, down_revision = "0013", "0012"
NAMES = ["reviews"]

def upgrade():
    Base.metadata.create_all(op.get_bind(), tables=[Base.metadata.tables[n] for n in NAMES])

def downgrade():
    for n in reversed(NAMES):
        op.drop_table(n)
