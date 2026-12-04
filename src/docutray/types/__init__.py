"""Public type definitions for the DocuTray SDK.

This module exports all public types used by the SDK, including:
- Response models (Pydantic BaseModel classes)
- Request parameter types (TypedDicts)
- Literal types for status enums and constants
- Type aliases for file inputs

Example:
    >>> from docutray.types import (
    ...     ConversionResult,
    ...     ConversionStatus,
    ...     ConversionStatusType,
    ...     DocumentType,
    ... )
"""

# Conversion types
# Re-export internal types for public access
from .._types import (
    # Request parameter types
    Base64UploadParams,
    ClientOptions,
    ConvertParams,
    DocumentTypesListParams,
    # File types
    FileInput,
    FileUploadParams,
    IdentifyParams,
    ImageContentType,
    # Rate limit types
    QuotaExceededInfo,
    RateLimitInfo,
    RateLimitType,
    StepsRunParams,
    UrlUploadParams,
)
from .convert import (
    BoundingBox,
    ConversionResult,
    ConversionStatus,
    ConversionStatusType,
    FieldLocation,
    FieldLocations,
    PageDimensions,
)

# Document type types
from .document_type import (
    ConversionMode,
    DocumentType,
    ValidateData,
    ValidationErrorInfo,
    ValidationResult,
    ValidationWarningInfo,
)

# Identification types
from .identify import (
    DocumentTypeMatch,
    IdentificationResult,
    IdentificationStatus,
    IdentificationStatusType,
)

# Knowledge base types
from .knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseDocument,
    SearchResult,
    SearchResultItem,
    SyncResult,
)

# Shared types
from .shared import APIResponse, ErrorDetail, PaginatedResponse, Pagination

# Split types
from .split import (
    SplitBox,
    SplitConfidenceLevel,
    SplitPages,
    SplitRegion,
    SplitSegment,
    SplitSegmentDocumentType,
    SplitSegmentFlags,
    SplitStatus,
    SplitStatusType,
)

# Step types
from .step import (
    StepExecutionStatus,
    StepExecutionStatusType,
    StepIdentification,
    StepValidationSummary,
)

# Validation types
from .validation import (
    ConversionValidation,
    DSLDiagnostic,
    ValidationIssue,
    ValidationOutcome,
    ValidationSeverity,
    ValidationSource,
    ValidationSystemFailure,
)

# Webhook payload types
from .webhook import (
    ConversionWebhookPayload,
    IdentificationWebhookPayload,
    SplitWebhookPayload,
    StepWebhookPayload,
    WebhookEventType,
)

__all__ = [
    # ==========================================================================
    # Response Models (Pydantic)
    # ==========================================================================
    # Shared
    "APIResponse",
    "ErrorDetail",
    "PaginatedResponse",
    "Pagination",
    # Convert
    "ConversionResult",
    "ConversionStatus",
    "BoundingBox",
    "FieldLocation",
    "FieldLocations",
    "PageDimensions",
    # Validation
    "ConversionValidation",
    "DSLDiagnostic",
    "ValidationIssue",
    "ValidationOutcome",
    "ValidationSystemFailure",
    # Webhooks
    "ConversionWebhookPayload",
    "IdentificationWebhookPayload",
    "SplitWebhookPayload",
    "StepWebhookPayload",
    # Split
    "SplitBox",
    "SplitPages",
    "SplitRegion",
    "SplitSegment",
    "SplitSegmentDocumentType",
    "SplitSegmentFlags",
    "SplitStatus",
    # Identify
    "DocumentTypeMatch",
    "IdentificationResult",
    "IdentificationStatus",
    # Document Types
    "ConversionMode",
    "ValidateData",
    "DocumentType",
    "ValidationErrorInfo",
    "ValidationResult",
    "ValidationWarningInfo",
    # Steps
    "StepExecutionStatus",
    "StepIdentification",
    "StepValidationSummary",
    # Knowledge Bases
    "KnowledgeBase",
    "KnowledgeBaseDocument",
    "SearchResult",
    "SearchResultItem",
    "SyncResult",
    # ==========================================================================
    # Literal Types (Status Enums)
    # ==========================================================================
    "ConversionStatusType",
    "IdentificationStatusType",
    "SplitConfidenceLevel",
    "SplitStatusType",
    "StepExecutionStatusType",
    "ValidationSeverity",
    "ValidationSource",
    "WebhookEventType",
    "ImageContentType",
    "RateLimitType",
    # ==========================================================================
    # TypedDicts (Request Parameters)
    # ==========================================================================
    "ClientOptions",
    "FileUploadParams",
    "UrlUploadParams",
    "Base64UploadParams",
    "ConvertParams",
    "IdentifyParams",
    "DocumentTypesListParams",
    "StepsRunParams",
    "RateLimitInfo",
    "QuotaExceededInfo",
    # ==========================================================================
    # Type Aliases
    # ==========================================================================
    "FileInput",
]
