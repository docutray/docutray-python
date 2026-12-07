"""Tests for DSL validation rules and validation results."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

import httpx
import pytest
import respx

from docutray import (
    AsyncClient,
    BadRequestError,
    Client,
    ConversionWebhookPayload,
    DSLValidationError,
    ValidationOutcome,
    ValidationSystemFailure,
)
from docutray.types import (
    ConversionResult,
    ConversionStatus,
    DocumentType,
    IdentificationWebhookPayload,
    StepExecutionStatus,
    StepValidationSummary,
    StepWebhookPayload,
    ValidationResult,
)

DSL_RULES = "field.total greaterThan(0)"

DOCUMENT_TYPE = {
    "id": "dt_123",
    "codeType": "acme_invoice",
    "name": "Invoice",
    "description": "Invoices",
    "isPublic": False,
    "isDraft": True,
    "status": "DRAFT",
    "dslRules": DSL_RULES,
    "boundingBoxesEnabled": False,
    "conversionSpec": None,
}

ISSUE = {
    "field": "total",
    "value": -5,
    "rule": "greaterThan",
    "message": "El campo 'total' debe ser mayor que 0",
    "code": "VALIDATION_ERROR",
    "severity": "error",
    "source": "rule",
}

VALIDATE_RESPONSE = {
    "valid": False,
    "issues": [ISSUE],
    "errors": {"count": 1, "messages": [ISSUE["message"]]},
    "warnings": {"count": 0, "messages": []},
}

DSL_ERROR_BODY = {
    "error": "Reglas DSL inválidas",
    "errors": [{"line": 2, "column": 7, "message": "Se esperaba un operador"}],
}


def sent_json(route: respx.Route) -> object:
    return json.loads(route.calls.last.request.content)


class TestDocumentTypeDslRules:
    """dsl_rules on DocumentType, create() and update()."""

    def test_model_exposes_dsl_rules(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get("/api/document-types/dt_123").mock(
            return_value=httpx.Response(200, json={"data": DOCUMENT_TYPE})
        )

        doc_type = client.document_types.get("dt_123")

        assert doc_type.dslRules == DSL_RULES
        assert doc_type.boundingBoxesEnabled is False

    def test_create_sends_new_fields(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post("/api/document-types").mock(
            return_value=httpx.Response(201, json={"data": DOCUMENT_TYPE})
        )

        doc_type = client.document_types.create(
            name="Invoice",
            code_type="acme_invoice",
            description="Invoices",
            json_schema={"type": "object"},
            dsl_rules=DSL_RULES,
            bounding_boxes_enabled=False,
            conversion_spec={"columns": [{"header": "Total", "jsonPath": "$.total"}]},
        )

        body = sent_json(route)
        assert body["dslRules"] == DSL_RULES
        assert body["boundingBoxesEnabled"] is False
        assert body["conversionSpec"] == {
            "columns": [{"header": "Total", "jsonPath": "$.total"}]
        }
        assert doc_type.dslRules == DSL_RULES

    def test_create_omits_unset_fields(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post("/api/document-types").mock(
            return_value=httpx.Response(201, json={"data": DOCUMENT_TYPE})
        )

        client.document_types.create(
            name="Invoice",
            code_type="acme_invoice",
            description="Invoices",
            json_schema={"type": "object"},
        )

        body = sent_json(route)
        assert "dslRules" not in body
        assert "conversionSpec" not in body
        assert "boundingBoxesEnabled" not in body

    def test_update_omitted_dsl_rules_preserves(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.put("/api/document-types/dt_123").mock(
            return_value=httpx.Response(200, json={"data": DOCUMENT_TYPE})
        )

        client.document_types.update("dt_123", name="Invoice v2")

        assert sent_json(route) == {"name": "Invoice v2"}

    @pytest.mark.parametrize("value", [None, ""])
    def test_update_clears_dsl_rules(
        self, client: Client, mock_api: respx.MockRouter, value: str | None
    ) -> None:
        route = mock_api.put("/api/document-types/dt_123").mock(
            return_value=httpx.Response(
                200, json={"data": {**DOCUMENT_TYPE, "dslRules": None}}
            )
        )

        doc_type = client.document_types.update("dt_123", dsl_rules=value)

        assert sent_json(route) == {"dslRules": value}
        assert doc_type.dslRules is None

    def test_update_clears_conversion_spec(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.put("/api/document-types/dt_123").mock(
            return_value=httpx.Response(200, json={"data": DOCUMENT_TYPE})
        )

        client.document_types.update("dt_123", conversion_spec=None)

        assert sent_json(route) == {"conversionSpec": None}

    async def test_async_update_sets_dsl_rules(
        self, async_client: AsyncClient, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.put("/api/document-types/dt_123").mock(
            return_value=httpx.Response(200, json={"data": DOCUMENT_TYPE})
        )

        doc_type = await async_client.document_types.update(
            "dt_123", dsl_rules=DSL_RULES
        )

        assert sent_json(route) == {"dslRules": DSL_RULES}
        assert doc_type.dslRules == DSL_RULES

    def test_raw_update_sets_dsl_rules(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.put("/api/document-types/dt_123").mock(
            return_value=httpx.Response(200, json={"data": DOCUMENT_TYPE})
        )

        raw = client.document_types.with_raw_response.update("dt_123", dsl_rules=None)

        assert sent_json(route) == {"dslRules": None}
        assert raw.parse().dslRules == DSL_RULES


class TestValidate:
    """document_types.validate() with stored rules and dry-run DSL."""

    def test_validate_with_stored_rules(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post("/api/document-types/dt_123/validate").mock(
            return_value=httpx.Response(200, json=VALIDATE_RESPONSE)
        )

        result = client.document_types.validate("dt_123", {"total": -5})

        assert sent_json(route) == {"total": -5}
        assert result.valid is False
        assert not result.is_valid()
        assert result.issues[0].field == "total"
        assert result.issues[0].rule == "greaterThan"
        assert result.issues[0].value == -5
        assert result.issues[0].severity == "error"
        assert result.issues[0].source == "rule"
        assert result.errors.count == 1

    def test_validate_dry_run(self, client: Client, mock_api: respx.MockRouter) -> None:
        route = mock_api.post("/api/document-types/dt_123/validate").mock(
            return_value=httpx.Response(200, json=VALIDATE_RESPONSE)
        )

        client.document_types.validate("dt_123", {"total": -5}, dsl_rules=DSL_RULES)

        assert sent_json(route) == {"data": {"total": -5}, "dslRules": DSL_RULES}

    def test_validate_dry_run_without_dsl(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post("/api/document-types/dt_123/validate").mock(
            return_value=httpx.Response(
                200,
                json={
                    "valid": True,
                    "issues": [],
                    "errors": {"count": 0, "messages": []},
                    "warnings": {"count": 0, "messages": []},
                },
            )
        )

        result = client.document_types.validate("dt_123", {"total": -5}, dsl_rules=None)

        assert sent_json(route) == {"data": {"total": -5}, "dslRules": None}
        assert result.is_valid()

    def test_valid_is_authoritative(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/document-types/dt_123/validate").mock(
            return_value=httpx.Response(
                200,
                json={
                    "valid": True,
                    "issues": [{**ISSUE, "severity": "warning"}],
                    "errors": {"count": 0, "messages": []},
                    "warnings": {"count": 1, "messages": [ISSUE["message"]]},
                },
            )
        )

        result = client.document_types.validate("dt_123", {"total": -5})

        assert result.is_valid()
        assert result.has_warnings()

    def test_legacy_response_without_valid(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/document-types/dt_123/validate").mock(
            return_value=httpx.Response(
                200,
                json={
                    "errors": {"count": 1, "messages": ["bad"]},
                    "warnings": {"count": 0, "messages": []},
                },
            )
        )

        result = client.document_types.validate("dt_123", {})

        assert result.valid is None
        assert result.issues == []
        assert not result.is_valid()

    async def test_async_validate_dry_run(
        self, async_client: AsyncClient, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post("/api/document-types/dt_123/validate").mock(
            return_value=httpx.Response(200, json=VALIDATE_RESPONSE)
        )

        result = await async_client.document_types.validate(
            "dt_123", {"total": -5}, dsl_rules=DSL_RULES
        )

        assert sent_json(route) == {"data": {"total": -5}, "dslRules": DSL_RULES}
        assert result.issues[0].code == "VALIDATION_ERROR"

    async def test_async_raw_validate_dry_run(
        self, async_client: AsyncClient, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post("/api/document-types/dt_123/validate").mock(
            return_value=httpx.Response(200, json=VALIDATE_RESPONSE)
        )

        raw = await async_client.document_types.with_raw_response.validate(
            "dt_123", {"total": -5}, dsl_rules=""
        )

        assert sent_json(route) == {"data": {"total": -5}, "dslRules": ""}
        assert raw.parse().valid is False


class TestValidateReferenceDate:
    """reference_date (query parameter) and root-list documents in validate()."""

    RESPONSE = {**VALIDATE_RESPONSE, "referenceDate": "2024-09-30"}
    PATH = "/api/document-types/dt_123/validate"

    def test_reference_date_str_is_query_param(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=self.RESPONSE)
        )

        result = client.document_types.validate(
            "dt_123", {"total": -5}, reference_date="2024-09-30"
        )

        request = route.calls.last.request
        assert request.url.path == self.PATH
        assert dict(request.url.params) == {
            "dryRun": "false",
            "referenceDate": "2024-09-30",
        }
        assert sent_json(route) == {"total": -5}
        assert result.reference_date == date(2024, 9, 30)

    def test_reference_date_date_is_serialized(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=self.RESPONSE)
        )

        client.document_types.validate(
            "dt_123", {"total": -5}, reference_date=date(2024, 9, 3)
        )

        assert dict(route.calls.last.request.url.params) == {
            "dryRun": "false",
            "referenceDate": "2024-09-03",
        }

    def test_reference_date_with_dry_run_keeps_envelope(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=self.RESPONSE)
        )

        client.document_types.validate(
            "dt_123",
            {"total": -5},
            dsl_rules=DSL_RULES,
            reference_date="2024-09-30",
        )

        assert sent_json(route) == {"data": {"total": -5}, "dslRules": DSL_RULES}
        assert dict(route.calls.last.request.url.params) == {
            "dryRun": "true",
            "referenceDate": "2024-09-30",
        }

    def test_no_reference_date_sends_only_dry_run_flag(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=VALIDATE_RESPONSE)
        )

        result = client.document_types.validate("dt_123", {"total": -5})

        assert route.calls.last.request.url.query == b"dryRun=false"
        assert result.reference_date is None

    def test_datetime_is_rejected(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=self.RESPONSE)
        )

        with pytest.raises(TypeError, match="not a datetime"):
            client.document_types.validate(
                "dt_123", {}, reference_date=datetime(2024, 9, 30, 12, 0)
            )

        assert not route.called

    def test_invalid_reference_date_is_bad_request(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post(self.PATH).mock(
            return_value=httpx.Response(
                400, json={"error": "referenceDate must be a valid YYYY-MM-DD date"}
            )
        )

        with pytest.raises(BadRequestError) as exc_info:
            client.document_types.validate("dt_123", {}, reference_date="30/09/2024")

        assert not isinstance(exc_info.value, DSLValidationError)

    def test_root_list_document(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=self.RESPONSE)
        )
        rows = [{"total": 1}, {"total": -5}]

        client.document_types.validate("dt_123", rows)
        assert sent_json(route) == rows

        client.document_types.validate(
            "dt_123", rows, dsl_rules="field[*].total greaterThan(0)"
        )
        assert sent_json(route) == {
            "data": rows,
            "dslRules": "field[*].total greaterThan(0)",
        }

    def test_reference_date_by_field_name(self) -> None:
        result = ValidationResult(
            errors={"count": 0}, warnings={"count": 0}, reference_date=date(2024, 9, 30)
        )

        assert result.reference_date == date(2024, 9, 30)
        assert result.model_dump(by_alias=True)["referenceDate"] == date(2024, 9, 30)

    def test_validate_data_alias_is_exported(self) -> None:
        import docutray
        import docutray.types

        assert docutray.ValidateData is docutray.types.ValidateData
        assert "ValidateData" in docutray.__all__
        assert "ValidateData" in docutray.types.__all__

    def test_raw_validate_reference_date(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=self.RESPONSE)
        )

        raw = client.document_types.with_raw_response.validate(
            "dt_123", [{"total": -5}], reference_date=date(2024, 9, 30)
        )

        assert dict(route.calls.last.request.url.params) == {
            "dryRun": "false",
            "referenceDate": "2024-09-30",
        }
        assert sent_json(route) == [{"total": -5}]
        assert raw.parse().reference_date == date(2024, 9, 30)

    async def test_async_validate_reference_date(
        self, async_client: AsyncClient, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=self.RESPONSE)
        )

        result = await async_client.document_types.validate(
            "dt_123", [{"total": -5}], dsl_rules=None, reference_date="2024-09-30"
        )

        assert dict(route.calls.last.request.url.params) == {
            "dryRun": "true",
            "referenceDate": "2024-09-30",
        }
        assert sent_json(route) == {"data": [{"total": -5}], "dslRules": None}
        assert result.reference_date == date(2024, 9, 30)

    async def test_async_raw_validate_reference_date(
        self, async_client: AsyncClient, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=self.RESPONSE)
        )

        raw = await async_client.document_types.with_raw_response.validate(
            "dt_123", {"total": -5}, reference_date=date(2024, 9, 30)
        )

        assert dict(route.calls.last.request.url.params) == {
            "dryRun": "false",
            "referenceDate": "2024-09-30",
        }
        assert sent_json(route) == {"total": -5}
        assert raw.parse().reference_date == date(2024, 9, 30)

    async def test_async_datetime_is_rejected(
        self, async_client: AsyncClient, mock_api: respx.MockRouter
    ) -> None:
        with pytest.raises(TypeError):
            await async_client.document_types.validate(
                "dt_123", {}, reference_date=datetime(2024, 9, 30)
            )


# Document whose root keys are exactly the dry-run envelope's: with the stored
# rules it must still be validated as a document (docutray/docutray#1438).
ENVELOPE_SHAPED_DOCUMENT = {"data": {"total": -5}, "dslRules": "not rules"}

# (dsl_rules kwargs, data, expected dryRun, expected body)
DRY_RUN_CASES = [
    pytest.param({}, {"total": -5}, "false", {"total": -5}, id="stored-rules"),
    pytest.param(
        {},
        ENVELOPE_SHAPED_DOCUMENT,
        "false",
        ENVELOPE_SHAPED_DOCUMENT,
        id="stored-rules-envelope-shaped-document",
    ),
    pytest.param({}, [{"total": -5}], "false", [{"total": -5}], id="stored-rules-list"),
    pytest.param(
        {"dsl_rules": DSL_RULES},
        {"total": -5},
        "true",
        {"data": {"total": -5}, "dslRules": DSL_RULES},
        id="dry-run",
    ),
    pytest.param(
        {"dsl_rules": None},
        {"total": -5},
        "true",
        {"data": {"total": -5}, "dslRules": None},
        id="dry-run-none",
    ),
    pytest.param(
        {"dsl_rules": ""},
        {"total": -5},
        "true",
        {"data": {"total": -5}, "dslRules": ""},
        id="dry-run-empty",
    ),
    pytest.param(
        {"dsl_rules": DSL_RULES},
        [{"total": -5}],
        "true",
        {"data": [{"total": -5}], "dslRules": DSL_RULES},
        id="dry-run-list",
    ),
    pytest.param(
        {"dsl_rules": DSL_RULES},
        ENVELOPE_SHAPED_DOCUMENT,
        "true",
        {"data": ENVELOPE_SHAPED_DOCUMENT, "dslRules": DSL_RULES},
        id="dry-run-envelope-shaped-document",
    ),
]

REFERENCE_DATES = [
    pytest.param(None, {}, id="no-reference-date"),
    pytest.param(
        date(2024, 9, 30), {"referenceDate": "2024-09-30"}, id="reference-date"
    ),
]


class TestValidateDryRunFlag:
    """validate() always sends ?dryRun (docutray/docutray#1438)."""

    PATH = "/api/document-types/dt_123/validate"

    def _route(self, mock_api: respx.MockRouter) -> respx.Route:
        return mock_api.post(self.PATH).mock(
            return_value=httpx.Response(200, json=VALIDATE_RESPONSE)
        )

    @staticmethod
    def _assert_request(
        route: respx.Route,
        dry_run: str,
        extra_params: dict[str, str],
        body: object,
    ) -> None:
        request = route.calls.last.request
        assert request.url.path == TestValidateDryRunFlag.PATH
        assert dict(request.url.params) == {"dryRun": dry_run, **extra_params}
        assert request.url.params.get_list("dryRun") == [dry_run]
        assert sent_json(route) == body

    @pytest.mark.parametrize(("reference_date", "extra_params"), REFERENCE_DATES)
    @pytest.mark.parametrize(("kwargs", "data", "dry_run", "body"), DRY_RUN_CASES)
    def test_sync(
        self,
        client: Client,
        mock_api: respx.MockRouter,
        kwargs: dict[str, Any],
        data: Any,
        dry_run: str,
        body: object,
        reference_date: date | None,
        extra_params: dict[str, str],
    ) -> None:
        route = self._route(mock_api)

        client.document_types.validate(
            "dt_123", data, reference_date=reference_date, **kwargs
        )

        self._assert_request(route, dry_run, extra_params, body)

    @pytest.mark.parametrize(("reference_date", "extra_params"), REFERENCE_DATES)
    @pytest.mark.parametrize(("kwargs", "data", "dry_run", "body"), DRY_RUN_CASES)
    def test_sync_raw(
        self,
        client: Client,
        mock_api: respx.MockRouter,
        kwargs: dict[str, Any],
        data: Any,
        dry_run: str,
        body: object,
        reference_date: date | None,
        extra_params: dict[str, str],
    ) -> None:
        route = self._route(mock_api)

        raw = client.document_types.with_raw_response.validate(
            "dt_123", data, reference_date=reference_date, **kwargs
        )

        self._assert_request(route, dry_run, extra_params, body)
        assert raw.parse().valid is False

    @pytest.mark.parametrize(("reference_date", "extra_params"), REFERENCE_DATES)
    @pytest.mark.parametrize(("kwargs", "data", "dry_run", "body"), DRY_RUN_CASES)
    async def test_async(
        self,
        async_client: AsyncClient,
        mock_api: respx.MockRouter,
        kwargs: dict[str, Any],
        data: Any,
        dry_run: str,
        body: object,
        reference_date: date | None,
        extra_params: dict[str, str],
    ) -> None:
        route = self._route(mock_api)

        await async_client.document_types.validate(
            "dt_123", data, reference_date=reference_date, **kwargs
        )

        self._assert_request(route, dry_run, extra_params, body)

    @pytest.mark.parametrize(("reference_date", "extra_params"), REFERENCE_DATES)
    @pytest.mark.parametrize(("kwargs", "data", "dry_run", "body"), DRY_RUN_CASES)
    async def test_async_raw(
        self,
        async_client: AsyncClient,
        mock_api: respx.MockRouter,
        kwargs: dict[str, Any],
        data: Any,
        dry_run: str,
        body: object,
        reference_date: date | None,
        extra_params: dict[str, str],
    ) -> None:
        route = self._route(mock_api)

        raw = await async_client.document_types.with_raw_response.validate(
            "dt_123", data, reference_date=reference_date, **kwargs
        )

        self._assert_request(route, dry_run, extra_params, body)
        assert raw.parse().valid is False

    def test_datetime_rejected_before_request_in_dry_run(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = self._route(mock_api)

        with pytest.raises(TypeError, match="not a datetime"):
            client.document_types.validate(
                "dt_123",
                {},
                dsl_rules=DSL_RULES,
                reference_date=datetime(2024, 9, 30, 12, 0),
            )

        assert not route.called

    def test_dry_run_bad_request(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        message = "Con dryRun=true el cuerpo debe ser {data, dslRules}; falta: dslRules"
        mock_api.post(self.PATH).mock(
            return_value=httpx.Response(400, json={"error": message})
        )

        with pytest.raises(BadRequestError) as exc_info:
            client.document_types.validate("dt_123", {}, dsl_rules=DSL_RULES)

        assert exc_info.value.message == message


class TestDSLValidationError:
    """400 responses with DSL diagnostics."""

    def test_update_invalid_dsl(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.put("/api/document-types/dt_123").mock(
            return_value=httpx.Response(400, json=DSL_ERROR_BODY)
        )

        with pytest.raises(DSLValidationError) as exc_info:
            client.document_types.update("dt_123", dsl_rules="field.total >")

        error = exc_info.value
        assert isinstance(error, BadRequestError)
        assert error.status_code == 400
        assert error.message == "Reglas DSL inválidas"
        assert len(error.diagnostics) == 1
        assert error.diagnostics[0].line == 2
        assert error.diagnostics[0].column == 7
        assert error.diagnostics[0].message == "Se esperaba un operador"

    def test_validate_dry_run_invalid_dsl(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/document-types/dt_123/validate").mock(
            return_value=httpx.Response(400, json=DSL_ERROR_BODY)
        )

        with pytest.raises(DSLValidationError):
            client.document_types.validate("dt_123", {}, dsl_rules="field.total >")

    async def test_async_create_invalid_dsl(
        self, async_client: AsyncClient, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/document-types").mock(
            return_value=httpx.Response(400, json=DSL_ERROR_BODY)
        )

        with pytest.raises(DSLValidationError) as exc_info:
            await async_client.document_types.create(
                name="Invoice",
                code_type="acme_invoice",
                description="Invoices",
                json_schema={"type": "object"},
                dsl_rules="field.total >",
            )

        assert exc_info.value.diagnostics[0].line == 2

    def test_plain_bad_request_is_not_dsl_error(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/document-types/dt_123/validate").mock(
            return_value=httpx.Response(
                400, json={"error": "El dry-run solo acepta data y dslRules"}
            )
        )

        with pytest.raises(BadRequestError) as exc_info:
            client.document_types.validate("dt_123", {})

        assert not isinstance(exc_info.value, DSLValidationError)
        assert exc_info.value.message == "El dry-run solo acepta data y dslRules"

    def test_mixed_errors_are_not_dsl_error(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.put("/api/document-types/dt_123").mock(
            return_value=httpx.Response(
                400,
                json={
                    "error": "Invalid request",
                    "errors": [
                        {"line": 2, "column": 7, "message": "Se esperaba un operador"},
                        {"message": "missing line and column"},
                    ],
                },
            )
        )

        with pytest.raises(BadRequestError) as exc_info:
            client.document_types.update("dt_123", dsl_rules="field.total >")

        assert not isinstance(exc_info.value, DSLValidationError)

    def test_empty_errors_are_not_dsl_error(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.put("/api/document-types/dt_123").mock(
            return_value=httpx.Response(
                400, json={"error": "Invalid request", "errors": []}
            )
        )

        with pytest.raises(BadRequestError) as exc_info:
            client.document_types.update("dt_123", dsl_rules="")

        assert not isinstance(exc_info.value, DSLValidationError)

    def test_string_errors_are_not_dsl_error(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/convert").mock(
            return_value=httpx.Response(
                400, json={"message": "Validation error", "errors": ["bad url"]}
            )
        )

        with pytest.raises(BadRequestError) as exc_info:
            client.convert.run(url="https://example.com/a.pdf", document_type_code="x")

        assert not isinstance(exc_info.value, DSLValidationError)


class TestConversionValidation:
    """validation and field_locations on conversion results."""

    def test_sync_conversion_with_outcome(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/convert").mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": {"total": -5},
                    "validation": {"valid": False, "errors": [ISSUE], "warnings": []},
                    "field_locations": {
                        "coordinate_space": "page-relative",
                        "pages": [
                            {"page": 1, "width": 612, "height": 792, "unit": "pt"}
                        ],
                        "fields": [
                            {
                                "path": "$.total",
                                "page": 1,
                                "box": {"x0": 0.1, "y0": 0.2, "x1": 0.3, "y1": 0.25},
                                "confidence": None,
                            }
                        ],
                    },
                },
            )
        )

        result = client.convert.run(
            url="https://example.com/a.pdf", document_type_code="x"
        )

        assert isinstance(result.validation, ValidationOutcome)
        assert result.validation.valid is False
        assert result.validation.errors[0].rule == "greaterThan"
        assert result.field_locations is not None
        assert result.field_locations.fields[0].box.x1 == 0.3
        assert result.field_locations.pages[0].width == 612

    def test_sync_conversion_with_system_failure(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/convert").mock(
            return_value=httpx.Response(
                200, json={"data": {"total": 1}, "validation": {"status": "error"}}
            )
        )

        result = client.convert.run(
            url="https://example.com/a.pdf", document_type_code="x"
        )

        assert isinstance(result.validation, ValidationSystemFailure)
        assert result.validation.status == "error"
        assert result.field_locations is None

    def test_sync_conversion_with_skipped_validation(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/convert").mock(
            return_value=httpx.Response(
                200, json={"data": {"total": 1}, "validation": None}
            )
        )

        result = client.convert.run(
            url="https://example.com/a.pdf", document_type_code="x"
        )

        assert result.validation is None

    def test_async_status_with_validation(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get("/api/convert-async/status/conv_123").mock(
            return_value=httpx.Response(
                200,
                json={
                    "conversion_id": "conv_123",
                    "status": "SUCCESS",
                    "data": {"total": 1},
                    "validation": {
                        "valid": True,
                        "errors": [],
                        "warnings": [{**ISSUE, "severity": "warning", "field": ""}],
                    },
                },
            )
        )

        status = client.convert.get_status("conv_123")

        assert isinstance(status.validation, ValidationOutcome)
        assert status.validation.valid is True
        assert status.validation.warnings[0].field == ""

    def test_step_status_validation_summary(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get("/api/steps-async/status/exec_123").mock(
            return_value=httpx.Response(
                200,
                json={
                    "execution_id": "exec_123",
                    "status": "SUCCESS",
                    "data": {"total": -5},
                    "validation": {
                        "errors": {"count": 1, "messages": [ISSUE["message"]]},
                        "warnings": {"count": 0, "messages": []},
                    },
                },
            )
        )

        status = client.steps.get_status("exec_123")

        assert isinstance(status.validation, StepValidationSummary)
        assert status.validation.errors.count == 1


class TestWebhookPayloads:
    """Parsing webhook delivery bodies."""

    def test_conversion_completed(self) -> None:
        body = json.dumps(
            {
                "conversion_id": "conv_123",
                "status": "SUCCESS",
                "request_timestamp": "2024-01-15T10:30:00.000Z",
                "response_timestamp": "2024-01-15T10:30:15.000Z",
                "document_type_code": "invoice",
                "data": {"total": -5},
                "validation": {"valid": False, "errors": [ISSUE], "warnings": []},
            }
        )

        payload = ConversionWebhookPayload.model_validate_json(body)

        assert payload.conversion_id == "conv_123"
        assert isinstance(payload.validation, ValidationOutcome)
        assert payload.validation.errors[0].message == ISSUE["message"]

    def test_conversion_completed_system_failure(self) -> None:
        payload = ConversionWebhookPayload.model_validate(
            {
                "conversion_id": "conv_123",
                "status": "SUCCESS",
                "validation": {"status": "error"},
            }
        )

        assert isinstance(payload.validation, ValidationSystemFailure)

    def test_conversion_failed(self) -> None:
        payload = ConversionWebhookPayload.model_validate(
            {"conversion_id": "conv_123", "status": "ERROR", "error": "OCR failed"}
        )

        assert payload.validation is None
        assert payload.error == "OCR failed"

    def test_identification_completed(self) -> None:
        payload = IdentificationWebhookPayload.model_validate(
            {
                "identification_id": "idn_1",
                "status": "SUCCESS",
                "document_type": {
                    "code": "invoice",
                    "name": "Invoice",
                    "confidence": 0.95,
                },
                "alternatives": [],
            }
        )

        assert payload.document_type is not None
        assert payload.document_type.code == "invoice"

    def test_step_completed(self) -> None:
        payload = StepWebhookPayload.model_validate(
            {
                "step_execution_id": "exec_1",
                "step_id": "step_1",
                "step_name": "Convert",
                "status": "completed",
                "data": {"total": 1},
                "identification": None,
                "validation": {
                    "errors": {"count": 0, "messages": []},
                    "warnings": {"count": 1, "messages": ["check"]},
                },
            }
        )

        assert payload.validation is not None
        assert payload.validation.warnings.messages == ["check"]


class TestLenientParsing:
    """Off-spec payloads must not break parsing of informational fields."""

    def test_issue_accepts_null_field_and_unknown_enums(self) -> None:
        outcome = ValidationOutcome.model_validate(
            {
                "valid": False,
                "errors": [{"field": None, "severity": "fatal", "source": "llm"}],
            }
        )

        issue = outcome.errors[0]
        assert issue.field is None
        assert issue.severity == "fatal"
        assert issue.source == "llm"
        assert issue.code == ""
        assert outcome.warnings == []

    @pytest.mark.parametrize(
        "validation",
        [{"status": "skipped"}, {"status": "timeout", "retry": True}, {}],
    )
    def test_unknown_conversion_validation_falls_back_to_dict(
        self, validation: dict[str, object]
    ) -> None:
        result = ConversionResult.model_validate({"data": {}, "validation": validation})
        status = ConversionStatus.model_validate(
            {"conversion_id": "c_1", "status": "SUCCESS", "validation": validation}
        )
        payload = ConversionWebhookPayload.model_validate(
            {"conversion_id": "c_1", "status": "SUCCESS", "validation": validation}
        )

        for value in (result.validation, status.validation, payload.validation):
            assert value == validation
            assert not isinstance(value, ValidationOutcome | ValidationSystemFailure)

    def test_known_shapes_still_parse_to_models(self) -> None:
        outcome = ConversionResult.model_validate(
            {"data": {}, "validation": {"valid": True, "errors": [], "warnings": []}}
        )
        failure = ConversionResult.model_validate(
            {"data": {}, "validation": {"status": "error"}}
        )

        assert isinstance(outcome.validation, ValidationOutcome)
        assert isinstance(failure.validation, ValidationSystemFailure)

    @pytest.mark.parametrize("validation", [{}, {"errors": {"count": 1}}])
    def test_partial_step_summary(self, validation: dict[str, object]) -> None:
        status = StepExecutionStatus.model_validate(
            {"id": "se_1", "status": "SUCCESS", "validation": validation}
        )
        payload = StepWebhookPayload.model_validate(
            {
                "step_execution_id": "se_1",
                "step_id": "st_1",
                "status": "completed",
                "validation": validation,
            }
        )

        for summary in (status.validation, payload.validation):
            assert summary is not None
            assert summary.warnings.count == 0
            assert summary.warnings.messages == []

    def test_unknown_conversion_mode(self) -> None:
        doc_type = DocumentType.model_validate(
            {**DOCUMENT_TYPE, "conversionMode": "vision"}
        )

        assert doc_type.conversionMode == "vision"
