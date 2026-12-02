import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    owner_url: str
    raw_dir: Path
    web_dir: Path
    require_user: bool
    puppygraph_host: str
    puppygraph_password: str


def settings() -> Settings:
    env = os.environ
    return Settings(
        database_url=env.get("DATABASE_URL", ""),
        owner_url=env.get("DATABASE_OWNER_URL", ""),
        raw_dir=Path(env.get("RAW_DIR", "data/raw")),
        web_dir=Path(env.get("WEB_DIR", "web")),
        # Exigir o usuário é o padrão: esquecer a variável não pode abrir o acesso.
        require_user=env.get("REQUIRE_USER_HEADER", "1") != "0",
        puppygraph_host=env.get("PUPPYGRAPH_HOST", "puppygraph"),
        puppygraph_password=env.get("PUPPYGRAPH_PASSWORD", ""),
    )
