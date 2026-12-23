# HTTP Transport

## Purpose

Provides the HTTP layer with proper headers, timeout enforcement, connection pooling, and retry logic for API communication.

## Requirements

### Requirement: Authorization header

The HTTP transport SHALL include an Authorization header with Bearer token.

#### Scenario: Authorization header format
- **WHEN** any HTTP request is made
- **THEN** the request includes header `Authorization: Bearer {api_key}`

### Requirement: User-Agent header

The HTTP transport SHALL include a User-Agent header identifying the SDK.

#### Scenario: User-Agent format
- **WHEN** any HTTP request is made
- **THEN** the request includes header `User-Agent: docutray-python/{version}`
- **AND** `{version}` matches the SDK version from `_version.py`

### Requirement: Content-Type header for JSON

The HTTP transport SHALL set Content-Type header for requests with JSON body.

#### Scenario: JSON Content-Type
- **WHEN** a request with JSON body is made
- **THEN** the request includes header `Content-Type: application/json`

### Requirement: Accept header

The HTTP transport SHALL include Accept header for JSON responses.

#### Scenario: Accept JSON
- **WHEN** any HTTP request is made
- **THEN** the request includes header `Accept: application/json`

### Requirement: Timeout enforcement

The HTTP transport SHALL enforce the configured timeout on all requests.

#### Scenario: Request timeout
- **WHEN** a request exceeds the configured timeout
- **THEN** the request is aborted
- **AND** an appropriate timeout exception is raised

### Requirement: Default timeout of synchronous conversions

`convert.run()` and `identify.run()` SHALL wait up to 600 seconds for the response unless the client has an explicit timeout.

#### Scenario: No explicit timeout
- **WHEN** `convert.run()` is called on a client created without `timeout`
- **THEN** the read timeout of the request is 600 seconds

#### Scenario: Explicit timeout
- **WHEN** the client was created with a `timeout`
- **THEN** every method uses it

### Requirement: Retry of billable requests

Requests that start billable work (`convert.run()`, `convert.run_async()`, `identify.run()`, `identify.run_async()`, `split.create()` and `steps.run_async()`; sync, async and raw response) SHALL be retried only when the server did not start the work: `httpx.ConnectError`, `httpx.ConnectTimeout`, `httpx.PoolTimeout`, or status 429 or 503. Any other failure, unknown errors included, SHALL NOT be retried, whatever `max_retries` is, because sending the document again can be billed again. Status checks SHALL keep the general retry rule.

#### Scenario: Timeout or connection lost after sending
- **WHEN** a billable request times out while sending or waiting, or its connection is lost
- **THEN** it is sent only once
- **AND** the error says that sending the document again can be billed again

#### Scenario: Response cut halfway
- **WHEN** the body of a response to a billable request is cut, whatever its status (httpx reports a connection error, without the status)
- **THEN** the request is not sent again

#### Scenario: 500, 502 or 504
- **WHEN** a billable request receives a 500, 502 or 504
- **THEN** the request is not sent again
- **AND** for a 502 or 504, the error message says that sending the document again can be billed again

#### Scenario: File that can only be read once
- **WHEN** a billable request sends a file object that cannot seek and is not a pipe or a socket, and it receives a 429 or 503 or cannot connect
- **THEN** the request is not sent again, because it would send an empty document

#### Scenario: Refused connection, 429 or 503
- **WHEN** a billable request cannot connect, or receives a 429 or 503, and retries remain
- **THEN** it is retried after the calculated delay

### Requirement: Connection pooling

The HTTP transport SHALL use connection pooling for efficiency.

#### Scenario: Connection reuse
- **WHEN** multiple requests are made to the same host
- **THEN** connections are reused from the pool when available
