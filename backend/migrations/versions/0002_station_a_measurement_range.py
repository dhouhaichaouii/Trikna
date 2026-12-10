"""Align the existing hardware station with its calibrated measurement range."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

stations = sa.table(
    "stations", sa.column("id", sa.String), sa.column("source", sa.String), sa.column("info", sa.JSON)
)
configurations = sa.table(
    "station_configurations", sa.column("station_id", sa.String), sa.column("options", sa.JSON)
)


def update_station_a(upgrading):
    db = op.get_bind()
    station_a = (stations.c.id == "TRIKNA-LAB") & (stations.c.source == "HARDWARE")
    info = db.scalar(sa.select(stations.c.info).where(station_a))
    if info is None:
        return
    configuration = configurations.c.station_id == "TRIKNA-LAB"
    options = db.scalar(sa.select(configurations.c.options).where(configuration))
    if upgrading:
        info["max_water_level_cm"] = 10.0
    else:
        info.pop("max_water_level_cm", None)
    db.execute(stations.update().where(station_a).values(info=info))
    if options is not None:
        if upgrading:
            options["reference_distance_cm"] = 12.0
        elif options.get("reference_distance_cm") == 12.0:
            options["reference_distance_cm"] = 25.0
        db.execute(configurations.update().where(configuration).values(options=options))


def upgrade():
    update_station_a(upgrading=True)


def downgrade():
    update_station_a(upgrading=False)
