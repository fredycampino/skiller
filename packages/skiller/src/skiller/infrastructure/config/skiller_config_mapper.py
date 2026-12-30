import os
import re
from pathlib import Path

from pydantic import ValidationError

from skiller.domain.config.skiller_config import (
    RuntimeConfig,
    SkillerConfig,
    WebhooksConfig,
)
from skiller.infrastructure.config.skiller_config_schema import SkillerConfigModel

_PATH_VARIABLE = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")


class SkillerConfigMapper:
    def __init__(self, runtime_cwd: Path) -> None:
        self.runtime_cwd = runtime_cwd

    def from_json(
        self,
        raw_config: dict[str, object],
        *,
        base_path: Path,
    ) -> SkillerConfig:
        try:
            config = SkillerConfigModel.model_validate(raw_config)
        except ValidationError as exc:
            raise ValueError(f"Invalid Skiller config: {exc}") from exc

        flow_paths = self._resolve_paths(config.flow_paths, base_path=base_path)
        instruction_paths = self._resolve_paths(config.instruction_paths, base_path=base_path)

        return SkillerConfig(
            version=config.version,
            runtime=RuntimeConfig(
                db_path=config.runtime.db_path,
                log_level=config.runtime.log_level,
            ),
            webhooks=WebhooksConfig(
                host=config.webhooks.host,
                port=config.webhooks.port,
            ),
            flow_paths=flow_paths,
            instruction_paths=instruction_paths,
        )

    def _resolve_paths(self, paths: tuple[str, ...], *, base_path: Path) -> tuple[Path, ...]:
        resolved_paths: list[Path] = []
        for path_value in paths:
            resolved_value = path_value.replace(
                "{{runtime.cwd}}", str(self.runtime_cwd.resolve(strict=False))
            )
            if "{{" in resolved_value or "}}" in resolved_value:
                raise ValueError(f"Unsupported flow path template: {path_value}")
            variables = _PATH_VARIABLE.findall(resolved_value)
            if any(not os.environ.get(braced or plain, "").strip() for braced, plain in variables):
                continue
            resolved_value = _PATH_VARIABLE.sub(
                lambda match: os.environ[match.group(1) or match.group(2)],
                resolved_value,
            )
            path = Path(resolved_value).expanduser()
            if not path.is_absolute():
                path = base_path / path
            resolved_paths.append(path.resolve())
        return tuple(resolved_paths)
