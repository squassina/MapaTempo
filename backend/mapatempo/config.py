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
    ai_base_url: str
    ai_model: str
    ai_api_key: str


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
        # Servidor compatível com a API da OpenAI, como o llama.cpp: http://maquina:8080/v1. Vazio desliga o recurso.
        ai_base_url=env.get("AI_BASE_URL", ""),
        ai_model=env.get("AI_MODEL", "") or "local",
        ai_api_key=env.get("AI_API_KEY", ""),
    )
