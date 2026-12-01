"""收斂 `wow` 鏈與外部 schema（`lateterm`／`app`／`rentdezhun`）的版本分支。

`down_revision` 是 tuple 時 alembic 會把它當成 merge revision：
兩條分支都套用過之後才會走到這裡，本身不更動任何資料表或資料。
寫法比照 `20261103_02_merge_landlord_and_places.py`。
"""

revision = "20261105_02"
down_revision = ("20261105_01", "20260929_03")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
