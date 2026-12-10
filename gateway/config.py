from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    port: str
    baud: int
    url: str
    key: str
    station: str
    queue: Path

    @classmethod
    def load(cls):
        load_dotenv(Path(__file__).with_name(".env"))
        return cls(os.environ["TRIKNA_COM_PORT"], int(os.getenv("TRIKNA_SERIAL_BAUD", "115200")),
                   os.getenv("TRIKNA_API_URL", "http://127.0.0.1:8000/api/v1").rstrip("/"),
                   os.environ["TRIKNA_DEVICE_KEY"], os.environ["TRIKNA_STATION_ID"],
                   Path(os.getenv("TRIKNA_GATEWAY_QUEUE", str(Path(__file__).with_name("outbox.db")))))
