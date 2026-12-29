import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# Fuso dos municípios e das fontes. O banco e os registros ficam em UTC.
ZONE = ZoneInfo("America/Sao_Paulo")
# Reanálise pedida ao Open-Meteo e mostrada nas séries.
WEATHER_MODEL = "era5_seamless"


def today() -> date:
    return datetime.now(ZONE).date()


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
    ai_models: list[str]
    ai_api_key: str
    require_ai_key: bool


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
        # Serviço compatível com a API de chat da OpenAI: llama.cpp, Claude, OpenAI ou Gemini. Vazio desliga o recurso.
        ai_base_url=env.get("AI_BASE_URL", ""),
        # Em ordem de preferência: o seguinte entra quando o limite de uso do anterior acaba.
        ai_models=[name.strip() for name in env.get("AI_MODEL", "").split(",") if name.strip()] or ["local"],
        ai_api_key=env.get("AI_API_KEY", ""),
        # Cada visitante usa a própria chave, e a do operador é ignorada. É o padrão: esquecer a variável não pode gerar
        # cobrança para o operador.
        require_ai_key=env.get("REQUIRE_AI_KEY", "1") != "0",
    )
