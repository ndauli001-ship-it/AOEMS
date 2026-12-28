from alembic import op
from app.db import Base
revision, down_revision = "0003", "0002"
NAMES = ["grading_policies", "assessments", "marks", "submissions"]

def upgrade():
    Base.metadata.create_all(op.get_bind(), tables=[Base.metadata.tables[n] for n in NAMES])

def downgrade():
    for n in reversed(NAMES):
        op.drop_table(n)
