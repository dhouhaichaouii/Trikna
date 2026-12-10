from sqlalchemy import JSON, Column, ForeignKey, Index, Integer, LargeBinary, String, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    username = Column(String(100), primary_key=True)
    password = Column(String(256), nullable=False)


class Station(Base):
    __tablename__ = "stations"
    id = Column(String(40), primary_key=True)
    source = Column(String(12), nullable=False, index=True)
    info = Column(JSON, nullable=False)


class StationConfig(Base):
    __tablename__ = "station_configurations"
    station_id = Column(ForeignKey("stations.id"), primary_key=True)
    options = Column(JSON, nullable=False)


class Observation(Base):
    __tablename__ = "telemetry"
    id = Column(Integer, primary_key=True)
    station_id = Column(ForeignKey("stations.id"), nullable=False)
    source = Column(String(12), nullable=False)
    message_id = Column(String(128), nullable=False)
    timestamp = Column(String(32), nullable=False)
    received_at = Column(String(32), nullable=False)
    payload = Column(JSON, nullable=False)
    __table_args__ = (
        UniqueConstraint("station_id", "source", "message_id"),
        Index("ix_telemetry_station_time", "station_id", "timestamp", "id"),
    )


class StationRecord:
    id = Column(Integer, primary_key=True)
    station_id = Column(ForeignKey("stations.id"), nullable=False, index=True)
    timestamp = Column(String(32), nullable=False, index=True)
    data = Column(JSON, nullable=False)


class Prediction(StationRecord, Base):
    __tablename__ = "predictions"


class Alert(StationRecord, Base):
    __tablename__ = "alerts"
    kind = Column(String(50), nullable=False)
    active_key = Column(String(100), unique=True)
    acknowledged_by = Column(ForeignKey("users.username"))


class DeviceEvent(StationRecord, Base):
    __tablename__ = "device_events"


class Maintenance(StationRecord, Base):
    __tablename__ = "maintenance_records"


class CitizenReport(Base):
    __tablename__ = "citizen_reports"
    id = Column(Integer, primary_key=True)
    timestamp = Column(String(32), nullable=False)
    data = Column(JSON, nullable=False)
    photo = Column(LargeBinary)


class SimulationSession(Base):
    __tablename__ = "simulation_sessions"
    id = Column(Integer, primary_key=True)
    timestamp = Column(String(32), nullable=False)
    data = Column(JSON, nullable=False)


class Audit(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True)
    timestamp = Column(String(32), nullable=False)
    data = Column(JSON, nullable=False)


def database(url):
    engine = create_engine(url, connect_args={"timeout": 30} if url.startswith("sqlite") else {})
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def sqlite_settings(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA journal_mode=WAL")

    return engine, sessionmaker(bind=engine, expire_on_commit=False)


engine, Session = database(DATABASE)
