"""Shape of `manifest.yml`. Unknown keys and wrong types fail at load time."""

import re
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NAME = re.compile(r"[A-Za-z_]\w*")
RESERVED = frozenset({"in", "out"})

# JSON Schema spellings of the rules above, so `manifest_json_schema()` cannot
# drift from what `_check_identifier` enforces at load time.
NAME_PATTERN = f"^{NAME.pattern}$"
NOT_RESERVED = {"enum": sorted(RESERVED)}


def _check_identifier(value: str, what: str) -> str:
    if not NAME.fullmatch(value) or value in RESERVED:
        raise ValueError(
            f"{what} {value!r} must be a plain identifier, not 'in' or 'out'"
        )
    return value


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StepModel(_Strict):
    run: str = Field(
        description=(
            "Shell command for this step; `{in}` is the previous step's output "
            "(the source on the first step), `{out}` this step's output path, "
            "and `{name}` a named source or an earlier step's id."
        )
    )
    out: str | None = Field(
        default=None,
        description=(
            "File name this step writes through `{out}`; a plain name with no "
            "directory part, and required on the last step."
        ),
    )
    id: str | None = Field(
        default=None,
        description=(
            "Name later steps use to read this step's output in place of "
            "`{in}`; a plain identifier that is not 'in' or 'out'."
        ),
    )

    @field_validator("run")
    @classmethod
    def _run_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("'run' must not be empty")
        return value.strip()

    @field_validator("out")
    @classmethod
    def _out_is_file_name(cls, value: str | None) -> str | None:
        if value is not None and (not value or "/" in value):
            raise ValueError("'out' must be a plain file name")
        return value

    @field_validator("id")
    @classmethod
    def _id_is_identifier(cls, value: str | None) -> str | None:
        return None if value is None else _check_identifier(value, "step id")


class DatasetModel(_Strict):
    attribution: str = Field(
        default="", description="Credit line recorded with the dataset."
    )
    source: str | dict[str, str] = Field(
        min_length=1,
        description=(
            "Path to the input file, or a mapping of identifier to path when "
            "the dataset has several inputs; relative paths start at the "
            "manifest's folder."
        ),
    )
    steps: list[StepModel] = Field(
        min_length=1,
        description="Ordered commands; the last one writes the final output.",
    )

    @field_validator("source")
    @classmethod
    def _source_names(cls, value: str | dict[str, str]) -> str | dict[str, str]:
        if isinstance(value, dict):
            for key, path in value.items():
                _check_identifier(key, "source name")
                if not path:
                    raise ValueError(f"source '{key}' must be a path")
        return value

    @model_validator(mode="after")
    def _last_step_sets_out(self) -> Self:
        if self.steps[-1].out is None:
            raise ValueError("the last step must set 'out' (the final file name)")
        return self


class ManifestModel(_Strict):
    datasets: dict[str, DatasetModel] = Field(
        default_factory=dict,
        description="Datasets to build, keyed by name.",
    )


def manifest_json_schema() -> dict[str, Any]:
    """JSON Schema (draft 2020-12) for `manifest.yml`, for editors and agents."""
    schema = ManifestModel.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = "https://docs.jmrecondo.com/geomake/schema.json"
    schema["title"] = "Geomake Manifest"
    schema["description"] = (
        "Manifest declaring geospatial datasets, their sources, and ordered "
        "cached CLI steps."
    )

    step = schema["$defs"]["StepModel"]["properties"]
    step["run"]["minLength"] = 1
    out = _variant(step["out"], "string")
    out["minLength"] = 1
    out["pattern"] = "^[^/]+$"
    step_id = _variant(step["id"], "string")
    step_id["pattern"] = NAME_PATTERN
    step_id["not"] = NOT_RESERVED

    source = schema["$defs"]["DatasetModel"]["properties"]["source"]
    source.pop("minLength", None)  # not valid on a union; the branches carry it
    source_str = _variant(source, "string")
    source_str["minLength"] = 1
    source_obj = _variant(source, "object")
    source_obj["minProperties"] = 1
    source_obj["propertyNames"] = {"pattern": NAME_PATTERN, "not": NOT_RESERVED}
    source_obj["additionalProperties"] = {"type": "string", "minLength": 1}
    return schema


def _variant(schema: dict[str, Any], type_: str) -> dict[str, Any]:
    """The branch of a union (`anyOf`) property schema with the given `type`."""
    return next(branch for branch in schema["anyOf"] if branch.get("type") == type_)
