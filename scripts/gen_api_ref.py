#!/usr/bin/env python3
"""Generate API reference documentation from source code.

This script uses griffe to parse Python source files and generate
Markdown documentation for the DocuTray SDK public API.

Usage:
    python scripts/gen_api_ref.py

Output:
    docs/api/index.md - Module overview
    docs/api/client.md - Client and AsyncClient documentation
    docs/api/exceptions.md - Exception hierarchy documentation
    docs/api/responses.md - Page, AsyncPage and RawResponse documentation
    docs/api/resources/*.md - Resource class documentation
    docs/api/types/*.md - Type definition documentation
"""

from __future__ import annotations

import re
import sys
import textwrap
from pathlib import Path

try:
    import griffe
except ImportError:
    print("Error: griffe is required for API reference generation.")
    print("Install it with: pip install docutray[docs]")
    sys.exit(1)


def is_public(name: str) -> bool:
    """Check if a name represents a public API member."""
    return not name.startswith("_")


def is_field(name: str, member: griffe.Object | griffe.Alias) -> bool:
    """Check if a class member is a public field (``model_config`` is Pydantic's)."""
    return isinstance(member, griffe.Attribute) and is_public(name) and name != "model_config"


def format_signature(obj: griffe.Function | griffe.Class) -> str:
    """Format a function or class signature for documentation."""
    if isinstance(obj, griffe.Class):
        return f"class {obj.name}"

    kinds = griffe.ParameterKind
    params: list[str] = []
    keyword_marker_needed = True
    previous_kind = None
    for param in obj.parameters:
        kind = param.kind
        # `/` closes the positional-only parameters.
        if previous_kind == kinds.positional_only and kind != kinds.positional_only:
            params.append("/")
        # A bare `*` opens keyword-only parameters, unless `*args` already did.
        if kind == kinds.var_positional:
            keyword_marker_needed = False
        if kind == kinds.keyword_only and keyword_marker_needed:
            params.append("*")
            keyword_marker_needed = False
        prefix = "*" if kind == kinds.var_positional else "**" if kind == kinds.var_keyword else ""
        param_str = f"{prefix}{param.name}"
        if param.annotation:
            param_str += f": {param.annotation}"
        # griffe reports `()` / `{}` as the "default" of *args / **kwargs: not Python.
        variadic = kind in (kinds.var_positional, kinds.var_keyword)
        if not variadic and param.default is not None and str(param.default) != "":
            param_str += f" = {param.default}"
        params.append(param_str)
        previous_kind = kind
    if previous_kind == kinds.positional_only:
        params.append("/")

    returns = ""
    if obj.returns:
        returns = f" -> {obj.returns}"

    keyword = "async def" if "async" in obj.labels else "def"
    return f"{keyword} {obj.name}({', '.join(params)}){returns}"


def format_constructor(class_name: str, init: griffe.Function) -> str:
    """Format the call that creates an instance of a class."""
    signature = format_signature(init).removeprefix("def __init__(")
    signature = signature.removeprefix("self").removeprefix(", ")
    return f"{class_name}({signature.removesuffix(' -> None')}"


def first_paragraph(docstring: griffe.Docstring | None) -> str:
    """The first paragraph of a docstring, joined on one line (not only its first line)."""
    if not docstring:
        return ""
    paragraph = docstring.value.strip().split("\n\n", 1)[0]
    return " ".join(line.strip() for line in paragraph.splitlines())


def format_type_aliases(module: griffe.Module) -> list[str]:
    """Public module-level type aliases (e.g. ``Literal[...]`` unions) of a module."""
    lines: list[str] = []
    for name, member in module.members.items():
        if member.is_alias or not isinstance(member, griffe.Attribute) or not is_public(name):
            continue
        value = str(member.value) if member.value is not None else ""
        if not (value.startswith(("Literal[", "Union[")) or "TypeAlias" in str(member.annotation)):
            continue
        lines.append(f"### `{name}`\n")
        lines.append(f"```python\n{name} = {value}\n```\n")
        if member.docstring:
            lines.append(f"{first_paragraph(member.docstring)}\n")
    return lines


def extract_docstring_sections(docstring: str | None) -> dict[str, str]:
    """Extract Google-style docstring sections."""
    if not docstring:
        return {"description": "", "args": "", "returns": "", "raises": "", "example": ""}

    sections: dict[str, str] = {
        "description": "",
        "args": "",
        "returns": "",
        "raises": "",
        "example": "",
    }

    current_section = "description"
    current_content: list[str] = []

    for line in docstring.split("\n"):
        stripped = line.strip()

        # Check for section headers
        if stripped.lower() in ("args:", "arguments:"):
            sections[current_section] = textwrap.dedent("\n".join(current_content)).strip()
            current_section = "args"
            current_content = []
        elif stripped.lower() in ("returns:", "return:"):
            sections[current_section] = textwrap.dedent("\n".join(current_content)).strip()
            current_section = "returns"
            current_content = []
        elif stripped.lower() in ("raises:", "raise:", "exceptions:"):
            sections[current_section] = textwrap.dedent("\n".join(current_content)).strip()
            current_section = "raises"
            current_content = []
        elif stripped.lower() in ("example:", "examples:"):
            sections[current_section] = textwrap.dedent("\n".join(current_content)).strip()
            current_section = "example"
            current_content = []
        else:
            current_content.append(line)

    sections[current_section] = textwrap.dedent("\n".join(current_content)).strip()
    return sections


def format_entries(section: str) -> str:
    """Format an ``Args`` or ``Raises`` section as a Markdown list.

    Each entry is ``name: description``, and its other lines are indented.
    """
    entries: list[str] = []
    for line in section.splitlines():
        if not line.strip():
            continue
        entry = re.match(r"(\*{0,2}\w[\w.]*)(?: \([^)]*\))?:\s*(.*)", line)
        if entry:
            entries.append(f"- `{entry[1]}`: {entry[2]}".rstrip())
        elif entries:
            entries[-1] += f" {line.strip()}"
        else:
            entries.append(line.strip())
    return "\n".join(entries)


def format_example(section: str) -> str:
    """Remove the interactive prompts of an example, so it can be copied.

    Text and output between the statements become comments.
    """
    lines: list[str] = []
    for line in section.splitlines():
        stripped = line.strip()
        if stripped.startswith((">>>", "...")):
            lines.append(stripped[4:].rstrip())
        elif stripped and ">>>" in section:
            lines.append(f"# {stripped}")
        else:
            lines.append(line.rstrip())
    return "\n".join(lines).strip()


def format_description(docstring: griffe.Docstring) -> str:
    """Format a docstring without arguments: its text and its example."""
    sections = extract_docstring_sections(docstring.value)
    if not sections["example"]:
        return docstring.value
    example = format_example(sections["example"])
    return f"{sections['description']}\n\n**Example:**\n\n```python\n{example}\n```"


def format_method_doc(method: griffe.Function) -> str:
    """Format a method's documentation as Markdown."""
    lines = []

    # Method signature
    sig = format_signature(method)
    lines.append(f"#### `{method.name}`\n")
    lines.append(f"```python\n{sig}\n```\n")

    # Parse docstring
    docstring = method.docstring.value if method.docstring else None
    sections = extract_docstring_sections(docstring)

    if sections["description"]:
        lines.append(f"{sections['description']}\n")

    if sections["args"]:
        lines.append("**Arguments:**\n")
        lines.append(f"{format_entries(sections['args'])}\n")

    if sections["returns"]:
        lines.append("**Returns:**\n")
        lines.append(f"{sections['returns']}\n")

    if sections["raises"]:
        lines.append("**Raises:**\n")
        lines.append(f"{format_entries(sections['raises'])}\n")

    if sections["example"]:
        lines.append("**Example:**\n")
        lines.append(f"```python\n{format_example(sections['example'])}\n```\n")

    return "\n".join(lines)


def format_class_doc(cls: griffe.Class, *, constructor: bool = True) -> str:
    """Format a class's documentation as Markdown."""
    lines = []

    # Class header
    lines.append(f"### `{cls.name}`\n")

    # Class docstring
    if cls.docstring:
        sections = extract_docstring_sections(cls.docstring.value)
        if sections["description"]:
            lines.append(f"{sections['description']}\n")
        if sections["example"]:
            lines.append("**Example:**\n")
            lines.append(f"```python\n{format_example(sections['example'])}\n```\n")

    # Constructor: its arguments are described in the class or in __init__
    init_method = cls.members.get("__init__")
    # (resources, which take the client, come from its properties instead)
    if (
        constructor
        and isinstance(init_method, griffe.Function)
        and "client" not in init_method.parameters
    ):
        args = ""
        for docstring in (cls.docstring, init_method.docstring):
            if docstring and not args:
                args = extract_docstring_sections(docstring.value)["args"]
        if args:
            lines.append("**Constructor:**\n")
            lines.append(f"```python\n{format_constructor(cls.name, init_method)}\n```\n")
            lines.append("**Arguments:**\n")
            lines.append(f"{format_entries(args)}\n")

    # Public methods
    methods = []
    for name, member in cls.members.items():
        if isinstance(member, griffe.Function) and is_public(name) and name != "__init__":
            methods.append(member)

    if methods:
        lines.append("**Methods:**\n")
        for method in sorted(methods, key=lambda m: m.name):
            lines.append(format_method_doc(method))

    # Public properties
    properties = []
    for name, member in cls.members.items():
        if isinstance(member, griffe.Attribute) and is_public(name):
            if hasattr(member, "labels") and "property" in member.labels:
                properties.append(member)

    if properties:
        lines.append("**Properties:**\n")
        for prop in sorted(properties, key=lambda p: p.name):
            lines.append(f"- `{prop.name}`")
            if prop.docstring:
                lines[-1] += f": {first_paragraph(prop.docstring)}"
        lines.append("")

    return "\n".join(lines)


def generate_index(modules: dict[str, griffe.Module]) -> str:
    """Generate the index.md file content."""
    content = """# DocuTray Python SDK API Reference

This is the API reference for the DocuTray Python SDK.

## Installation

```bash
pip install docutray
```

## Modules

### Client

The main entry points for the SDK:

- [`Client`](client.md#client) - Synchronous client
- [`AsyncClient`](client.md#asyncclient) - Asynchronous client

### Exceptions

Error handling classes:

- [Exception Hierarchy](exceptions.md)

### Pages and raw responses

- [`Page`](responses.md#page) - What `list()` returns
- [`AsyncPage`](responses.md#asyncpage) - What `list()` returns with `AsyncClient`
- [`RawResponse`](responses.md#rawresponse) - What the `with_raw_response` methods return

### Helpers

- [Split helpers](split.md) - Crop each segment of a split (`docutray.split`, needs `docutray[split]`)

### Resources

API resource classes:

- [Convert](resources/convert.md) - Document conversion
- [Identify](resources/identify.md) - Document identification
- [Split](resources/split.md) - Split a file into typed segments
- [DocumentTypes](resources/document_types.md) - Document type catalog
- [Steps](resources/steps.md) - Step execution
- [KnowledgeBases](resources/knowledge_bases.md) - Knowledge base operations

### Types

Response and model types:

- [Convert Types](types/convert.md)
- [Identify Types](types/identify.md)
- [Split Types](types/split.md)
- [Document Type Types](types/document_type.md)
- [Step Types](types/step.md)
- [Knowledge Base Types](types/knowledge_base.md)
- [Validation Types](types/validation.md)
- [Webhook Types](types/webhook.md)
- [Shared Types](types/shared.md)
"""
    return content


def generate_client_doc(module: griffe.Module) -> str:
    """Generate client.md documentation."""
    lines = ["# Client\n"]
    lines.append("The main client classes for interacting with the DocuTray API.\n")

    for name in ["Client", "AsyncClient"]:
        if name in module.members:
            cls = module.members[name]
            if isinstance(cls, griffe.Class):
                lines.append(format_class_doc(cls))

    return "\n".join(lines)


def exception_classes(module: griffe.Module) -> list[tuple[griffe.Class, int]]:
    """Public exceptions of the module and their depth, each one under its base."""
    classes = [
        member
        for name, member in module.members.items()
        if isinstance(member, griffe.Class) and is_public(name)
    ]
    names = {cls.name for cls in classes}

    def below(base: str | None, depth: int) -> list[tuple[griffe.Class, int]]:
        found: list[tuple[griffe.Class, int]] = []
        for cls in classes:
            bases = [str(b) for b in cls.bases if str(b) in names]
            if (base in bases) if base else not bases:
                found.append((cls, depth))
                found.extend(below(cls.name, depth + 1))
        return found

    return below(None, 0)


def format_exception_tree(exceptions: list[tuple[griffe.Class, int]]) -> str:
    """Draw the hierarchy, with the HTTP status that each docstring mentions."""
    lines: list[str] = []
    open_levels: set[int] = set()
    # From the end, to know whether a sibling follows
    for cls, depth in reversed(exceptions):
        open_levels = {level for level in open_levels if level <= depth}
        prefix = "".join("│   " if level in open_levels else "    " for level in range(1, depth))
        if depth:
            prefix += "├── " if depth in open_levels else "└── "
        open_levels.add(depth)
        status = re.search(r"\b[45](?:\d\d|xx)\b", first_paragraph(cls.docstring))
        lines.append(f"{prefix}{cls.name}{f' ({status[0]})' if status else ''}")
    return "\n".join(reversed(lines))


def generate_exceptions_doc(module: griffe.Module) -> str:
    """Generate exceptions.md documentation."""
    exceptions = exception_classes(module)
    lines = ["# Exceptions\n"]
    lines.append("Exception classes for error handling in the DocuTray SDK.\n")

    lines.append("## Exception Hierarchy\n")
    lines.append(f"```\n{format_exception_tree(exceptions)}\n```\n")

    for cls, _depth in exceptions:
        lines.append(format_class_doc(cls))

    return "\n".join(lines)


def generate_resource_doc(module: griffe.Module, resource_name: str) -> str:
    """Generate documentation for a resource module."""
    lines = [f"# {resource_name}\n"]

    # Get module docstring
    if module.docstring:
        lines.append(f"{format_description(module.docstring)}\n")

    # Document public classes
    for name, member in sorted(module.members.items()):
        if isinstance(member, griffe.Class) and is_public(name):
            lines.append(format_class_doc(member))

    return "\n".join(lines)


def generate_types_doc(module: griffe.Module, type_name: str) -> str:
    """Generate documentation for a types module."""
    lines = [f"# {type_name} Types\n"]

    # Get module docstring
    if module.docstring:
        lines.append(f"{format_description(module.docstring)}\n")

    # Type aliases (Literal unions) defined in the module
    lines.extend(format_type_aliases(module))

    # Document public classes (Pydantic models)
    for name, member in sorted(module.members.items()):
        if isinstance(member, griffe.Class) and is_public(name):
            lines.append(f"### `{name}`\n")
            if member.docstring:
                lines.append(f"{format_description(member.docstring)}\n")

            # Document fields
            fields = []
            for field_name, field in member.members.items():
                if is_field(field_name, field):
                    fields.append((field_name, field))

            if fields:
                lines.append("**Fields:**\n")
                for field_name, field in sorted(fields):
                    annotation = field.annotation if field.annotation else "Any"
                    desc = ""
                    if field.docstring:
                        desc = f" - {first_paragraph(field.docstring)}"
                    lines.append(f"- `{field_name}`: `{annotation}`{desc}\n")

            # Public methods of the model (wait(), is_success(), ...)
            methods = [
                method
                for method_name, method in member.members.items()
                if isinstance(method, griffe.Function) and is_public(method_name)
            ]
            if methods:
                lines.append("**Methods:**\n")
                for method in sorted(methods, key=lambda m: m.name):
                    lines.append(format_method_doc(method))

    return "\n".join(lines)


def generate_responses_doc(package: griffe.Module) -> str:
    """Generate documentation for what list() and with_raw_response return."""
    lines = [
        "# Pages and raw responses\n",
        "`list()` methods return a `Page`, or an `AsyncPage` with `AsyncClient`. "
        "`with_raw_response` methods return a `RawResponse`.\n",
    ]
    for path in ("_pagination.Page", "_pagination.AsyncPage", "_response.RawResponse"):
        # The SDK creates them: their constructors are internal
        lines.append(format_class_doc(package[path], constructor=False))
    return "\n".join(lines)


def generate_helpers_doc(module: griffe.Module, title: str) -> str:
    """Generate documentation for a helper module: constants, functions, classes.

    Only the names in the module's ``__all__`` are documented, in that order
    grouped by kind.
    """
    lines = [f"# {title}\n"]
    if module.docstring:
        sections = extract_docstring_sections(module.docstring.value)
        if sections["description"]:
            lines.append(f"{sections['description']}\n")
        if sections["example"]:
            lines.append("**Example:**\n")
            lines.append(f"```python\n{format_example(sections['example'])}\n```\n")

    exported = [name for name in (module.exports or []) if isinstance(name, str)]
    members = [module.members[name] for name in exported if name in module.members]

    constants = [m for m in members if isinstance(m, griffe.Attribute)]
    if constants:
        lines.append("### Constants\n")
        for const in constants:
            value = f" = {const.value}" if const.value is not None else ""
            desc = f" - {first_paragraph(const.docstring)}" if const.docstring else ""
            lines.append(f"- `{const.name}{value}`{desc}\n")

    functions = [m for m in members if isinstance(m, griffe.Function)]
    if functions:
        lines.append("### Functions\n")
        for function in functions:
            lines.append(format_method_doc(function))

    for cls in (m for m in members if isinstance(m, griffe.Class)):
        lines.append(format_class_doc(cls))
        fields = [
            (name, field)
            for name, field in cls.members.items()
            if is_field(name, field)
        ]
        if fields:
            lines.append("**Fields:**\n")
            for name, field in fields:
                annotation = field.annotation if field.annotation else "Any"
                desc = f" - {first_paragraph(field.docstring)}" if field.docstring else ""
                lines.append(f"- `{name}`: `{annotation}`{desc}\n")

    return "\n".join(lines)


def main(docs_path: Path | None = None) -> None:
    """Generate API reference documentation, in ``docs/api`` by default."""
    project_root = Path(__file__).parent.parent
    docs_path = docs_path or project_root / "docs" / "api"

    # Create output directories
    docs_path.mkdir(parents=True, exist_ok=True)
    (docs_path / "resources").mkdir(exist_ok=True)
    (docs_path / "types").mkdir(exist_ok=True)

    print("Loading docutray package...")

    # Load the package using griffe
    try:
        package = griffe.load("docutray", search_paths=[str(project_root / "src")])
    except Exception as e:
        print(f"Error loading package: {e}")
        sys.exit(1)

    print("Generating documentation...")

    # Generate index
    (docs_path / "index.md").write_text(generate_index({}))
    print("  Generated index.md")

    # Generate client documentation
    if "_client" in package.members:
        client_module = package.members["_client"]
        if isinstance(client_module, griffe.Module):
            (docs_path / "client.md").write_text(generate_client_doc(client_module))
            print("  Generated client.md")

    # Generate exceptions documentation
    if "_exceptions" in package.members:
        exc_module = package.members["_exceptions"]
        if isinstance(exc_module, griffe.Module):
            (docs_path / "exceptions.md").write_text(generate_exceptions_doc(exc_module))
            print("  Generated exceptions.md")

    # Generate the documentation of pages and raw responses
    (docs_path / "responses.md").write_text(generate_responses_doc(package))
    print("  Generated responses.md")

    # Generate the crop helpers of docutray.split
    if "split" in package.members:
        split_module = package.members["split"]
        if isinstance(split_module, griffe.Module):
            (docs_path / "split.md").write_text(
                generate_helpers_doc(split_module, "Split helpers")
            )
            print("  Generated split.md")

    # Generate resource documentation
    resources = {
        "convert": "Convert",
        "identify": "Identify",
        "split": "Split",
        "document_types": "Document Types",
        "steps": "Steps",
        "knowledge_bases": "Knowledge Bases",
    }

    if "resources" in package.members:
        resources_pkg = package.members["resources"]
        if isinstance(resources_pkg, griffe.Module):
            for module_name, display_name in resources.items():
                if module_name in resources_pkg.members:
                    res_module = resources_pkg.members[module_name]
                    if isinstance(res_module, griffe.Module):
                        filename = f"{module_name}.md"
                        (docs_path / "resources" / filename).write_text(
                            generate_resource_doc(res_module, display_name)
                        )
                        print(f"  Generated resources/{filename}")

    # Generate types documentation
    types_modules = {
        "convert": "Convert",
        "identify": "Identify",
        "split": "Split",
        "document_type": "Document Type",
        "step": "Step",
        "knowledge_base": "Knowledge Base",
        "validation": "Validation",
        "webhook": "Webhook",
        "shared": "Shared",
    }

    if "types" in package.members:
        types_pkg = package.members["types"]
        if isinstance(types_pkg, griffe.Module):
            for module_name, display_name in types_modules.items():
                if module_name in types_pkg.members:
                    type_module = types_pkg.members[module_name]
                    if isinstance(type_module, griffe.Module):
                        filename = f"{module_name}.md"
                        (docs_path / "types" / filename).write_text(
                            generate_types_doc(type_module, display_name)
                        )
                        print(f"  Generated types/{filename}")

    print("\nAPI reference generation complete!")
    print(f"Output directory: {docs_path}")


if __name__ == "__main__":
    main()
