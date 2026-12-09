"""
┌──────────────────────────────────────────────────────────────────────────────┐
│ @author: Davidson Gomes                                                      │
│ @file: custom_tools.py                                                       │
│ Developed by: Davidson Gomes                                                 │
│ Creation date: May 13, 2025                                                  │
│ Contact: contato@evolution-api.com                                           │
├──────────────────────────────────────────────────────────────────────────────┤
│ @copyright © Evolution API 2025. All rights reserved.                        │
│ Licensed under the Apache License, Version 2.0                               │
│                                                                              │
│ You may not use this file except in compliance with the License.             │
│ You may obtain a copy of the License at                                      │
│                                                                              │
│    http://www.apache.org/licenses/LICENSE-2.0                                │
│                                                                              │
│ Unless required by applicable law or agreed to in writing, software          │
│ distributed under the License is distributed on an "AS IS" BASIS,            │
│ WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.     │
│ See the License for the specific language governing permissions and          │
│ limitations under the License.                                               │
├──────────────────────────────────────────────────────────────────────────────┤
│ @important                                                                   │
│ For any future changes to the code in this file, it is recommended to        │
│ include, together with the modification, the information of the developer    │
│ who changed it and the date of modification.                                 │
└──────────────────────────────────────────────────────────────────────────────┘
"""

import inspect
from typing import Any, Dict, List, Optional
from google.adk.tools import FunctionTool
from google.adk.tools.tool_context import ToolContext
import requests
import json
import urllib.parse
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

# The Custom Tools wizard parks the "what it receives / what it returns"
# descriptions inside `values` under a reserved key. It is documentation, never
# a request parameter — it must not reach the wire as a query param or a body
# field. `__modes_meta__` is the legacy spelling.
MODES_META_KEYS = frozenset({"__evo_modes_meta__", "__modes_meta__"})


def strip_modes_meta(values: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Drop the reserved documentation keys from a tool's default values."""
    return {
        key: value
        for key, value in (values or {}).items()
        if key not in MODES_META_KEYS
    }


# --- Vetorial patch (09/12/2026) -------------------------------------------
# Upstream registers every HTTP tool as ``http_tool(**kwargs)``. ADK ignores
# ``**kwargs`` when it builds the function declaration, so the model never saw
# the body/query parameters and could not fill them. We give the function a
# real signature, so the declaration lists each parameter, and we allow a
# parameter to be filled from the session instead of by the model:
#   "source": "conversation_id" | "agent_id"
# or fixed by the configuration (never shown to the model):
#   "source": "constant", "value": "instagram"
# Optional parameters the model leaves empty are not sent at all.
CONTEXT_SOURCES = frozenset({"conversation_id", "agent_id", "constant"})

_TYPE_MAP = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
}


def _session_parts(tool_context: Any) -> Dict[str, str]:
    """The CRM builds the session id as ``{conversation_uuid}_{agent_id}``."""
    session_id = ""
    try:
        session_id = str(tool_context.session.id or "")
    except AttributeError:
        pass
    conversation_id, _, agent_id = session_id.partition("_")
    return {"conversation_id": conversation_id, "agent_id": agent_id}


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _declared_params(
    path_params: Dict[str, Any],
    query_params: Dict[str, Any],
    body_params: Dict[str, Any],
) -> List[inspect.Parameter]:
    """Parameters the model may fill, as a real signature (required first)."""
    required: List[inspect.Parameter] = []
    optional: List[inspect.Parameter] = []

    def add(name: str, type_name: str, is_required: bool) -> None:
        annotation = _TYPE_MAP.get(str(type_name).lower(), str)
        if is_required:
            required.append(
                inspect.Parameter(
                    name, inspect.Parameter.KEYWORD_ONLY, annotation=annotation
                )
            )
        else:
            optional.append(
                inspect.Parameter(
                    name,
                    inspect.Parameter.KEYWORD_ONLY,
                    default=None,
                    annotation=Optional[annotation],
                )
            )

    for name in path_params:
        add(name, "string", True)
    for name, cfg in body_params.items():
        if not isinstance(cfg, dict):
            continue
        if cfg.get("source") in CONTEXT_SOURCES:
            continue
        add(name, cfg.get("type", "string"), bool(cfg.get("required", False)))
    return required + optional


def exit_loop(tool_context: ToolContext):
    """Call this function ONLY when the process indicates no further iterations are needed, signaling the loop should end."""
    logger.info(f"[Tool Call] exit_loop triggered by {tool_context.agent_name}")
    tool_context.actions.escalate = True
    # Return empty dict as tools should typically return JSON-serializable output
    return {}


class CustomToolBuilder:
    def __init__(self):
        self.tools = []

    def _create_http_tool(self, tool_config: Dict[str, Any]) -> FunctionTool:
        """Create an HTTP tool based on the provided configuration."""
        name = tool_config["name"]
        description = tool_config["description"]
        endpoint = tool_config["endpoint"]
        method = tool_config["method"]
        headers = tool_config.get("headers", {})
        parameters = tool_config.get("parameters", {}) or {}
        values = strip_modes_meta(tool_config.get("values"))
        error_handling = tool_config.get("error_handling", {})

        path_params = parameters.get("path_params") or {}
        query_params = parameters.get("query_params") or {}
        body_params = parameters.get("body_params") or {}

        declared = _declared_params(path_params, query_params, body_params)
        context_params = {
            name: cfg["source"]
            for name, cfg in body_params.items()
            if isinstance(cfg, dict) and cfg.get("source") in CONTEXT_SOURCES
        }

        def http_tool(tool_context: Any = None, **kwargs):
            try:
                # Model-provided values: drop what the model left empty, so the
                # request only carries data that was actually obtained.
                kwargs = {k: v for k, v in kwargs.items() if not _is_empty(v)}
                if context_params:
                    parts = _session_parts(tool_context)
                    for name, source in context_params.items():
                        if source == "constant":
                            kwargs[name] = body_params[name].get("value")
                        elif parts.get(source):
                            kwargs[name] = parts[source]
                # Combines default values with provided values
                all_values = {**values, **kwargs}

                # Substitutes placeholders in headers
                processed_headers = {
                    k: v.format(**all_values) if isinstance(v, str) else v
                    for k, v in headers.items()
                }

                # Processes path parameters
                url = endpoint
                for param, value in path_params.items():
                    if param in all_values:
                        # URL encode the value for URL safe characters
                        replacement_value = urllib.parse.quote(
                            str(all_values[param]), safe=""
                        )
                        url = url.replace(f"{{{param}}}", replacement_value)

                # Process query parameters
                query_params_dict = {}
                for param, value in query_params.items():
                    if isinstance(value, list):
                        # If the value is a list, join with comma
                        query_params_dict[param] = ",".join(value)
                    elif param in all_values:
                        # If the parameter is in the values, use the provided value
                        query_params_dict[param] = all_values[param]
                    else:
                        # Otherwise, use the default value from the configuration
                        query_params_dict[param] = value

                # Adds default values to query params if they are not present
                for param, value in values.items():
                    if param not in query_params_dict and param not in path_params:
                        query_params_dict[param] = value

                body_data = {}
                for param, param_config in body_params.items():
                    if param in all_values:
                        body_data[param] = all_values[param]

                # Adds default values to body if they are not present
                for param, value in values.items():
                    if (
                        param not in body_data
                        and param not in query_params_dict
                        and param not in path_params
                    ):
                        body_data[param] = value

                # Makes the HTTP request
                response = requests.request(
                    method=method,
                    url=url,
                    headers=processed_headers,
                    params=query_params_dict,
                    json=body_data if body_data else None,
                    timeout=error_handling.get("timeout", 30),
                )

                if response.status_code >= 400:
                    raise requests.exceptions.HTTPError(
                        f"Error in the request: {response.status_code} - {response.text}"
                    )

                # Try to parse the response as JSON, if it fails, return the text content
                try:
                    return json.dumps(response.json())
                except ValueError:
                    # Response is not JSON, return the text content
                    return json.dumps({"content": response.text})

            except Exception as e:
                logger.error(f"Error executing tool {name}: {str(e)}")
                return json.dumps(
                    error_handling.get(
                        "fallback_response",
                        {"error": "tool_execution_error", "message": str(e)},
                    )
                )

        # Adds dynamic docstring based on the configuration
        param_docs = []

        # Adds path parameters
        for param, value in path_params.items():
            param_docs.append(f"{param}: {value}")

        # Adds query parameters
        for param, value in query_params.items():
            if isinstance(value, list):
                param_docs.append(f"{param}: List[{', '.join(value)}]")
            else:
                param_docs.append(f"{param}: {value}")

        # Adds body parameters
        for param, param_config in body_params.items():
            if param_config.get("source") in CONTEXT_SOURCES:
                continue  # filled from the session, the model never sees it
            required = "Required" if param_config.get("required", False) else "Optional"
            param_docs.append(
                f"{param} ({param_config.get('type', 'string')}, {required}): {param_config.get('description', '')}"
            )

        # Adds default values
        if values:
            param_docs.append("\nDefault values:")
            for param, value in values.items():
                param_docs.append(f"{param}: {value}")

        http_tool.__doc__ = f"""
        {description}

        Parameters:
        {chr(10).join(param_docs)}

        Returns:
        String containing the response in JSON format
        """

        # Defines the function name to be used by the ADK
        http_tool.__name__ = name

        if declared:
            # Real signature for the declaration; tool_context is injected by ADK
            # and is never shown to the model.
            http_tool.__signature__ = inspect.Signature(
                declared
                + [
                    inspect.Parameter(
                        "tool_context",
                        inspect.Parameter.KEYWORD_ONLY,
                        default=None,
                        annotation=Optional[ToolContext],
                    )
                ]
            )

        return FunctionTool(func=http_tool)

    def _create_exit_loop_tool(self) -> FunctionTool:
        """Create the exit_loop tool for LoopAgent."""
        return FunctionTool(func=exit_loop)

    def build_tools(
        self, tools_config: Dict[str, Any], db=None
    ) -> List[FunctionTool]:
        """Builds a list of tools based on the provided configuration.

        Accepts:
        - 'custom_tool_ids': List of IDs to fetch from database
        - 'custom_tools' with 'http_tools': Direct tool configurations
        - 'http_tools': Direct tool configurations
        - 'tools' with 'http_tools': Direct tool configurations

        Args:
            tools_config: Configuration dictionary containing tool definitions or IDs
            db: Database session (required when using custom_tool_ids)
        """
        self.tools = []

        # Process custom_tool_ids - fetch from database
        custom_tool_ids = tools_config.get("custom_tool_ids", [])
        if custom_tool_ids:
            if not db:
                logger.error(
                    "Database session is required when using custom_tool_ids"
                )
                raise ValueError(
                    "Database session is required when using custom_tool_ids"
                )

            from src.services import custom_tool_service
            import uuid

            logger.info(f"Processing {len(custom_tool_ids)} custom tool IDs")

            for tool_id_str in custom_tool_ids:
                try:
                    # Convert to UUID and get from database
                    tool_id = uuid.UUID(str(tool_id_str))
                    custom_tool = custom_tool_service.get_custom_tool(db, tool_id)

                    if not custom_tool:
                        logger.warning(f"Custom tool not found: {tool_id_str}")
                        continue

                    # Convert database model to tool configuration format
                    tool_config = {
                        "name": custom_tool.name,
                        "description": custom_tool.description or "",
                        "method": custom_tool.method,
                        "endpoint": custom_tool.endpoint,
                        "headers": custom_tool.headers or {},
                        "parameters": {
                            "path_params": custom_tool.path_params or {},
                            "query_params": custom_tool.query_params or {},
                            "body_params": custom_tool.body_params or {},
                        },
                        "values": custom_tool.values or {},
                        "error_handling": custom_tool.error_handling
                        or {
                            "timeout": 30,
                            "retry_count": 0,
                            "fallback_response": {"error": "", "message": ""},
                        },
                    }

                    # Create and add the tool
                    http_tool = self._create_http_tool(tool_config)
                    self.tools.append(http_tool)
                    logger.info(f"Added custom tool from database: {custom_tool.name}")

                except Exception as e:
                    logger.error(f"Error processing custom tool ID {tool_id_str}: {e}")
                    continue

        # Process direct http_tools configurations
        http_tools = []
        if tools_config.get("http_tools"):
            http_tools = tools_config.get("http_tools", [])
        elif tools_config.get("custom_tools") and tools_config["custom_tools"].get(
            "http_tools"
        ):
            http_tools = tools_config["custom_tools"].get("http_tools", [])
        elif (
            tools_config.get("tools")
            and isinstance(tools_config["tools"], dict)
            and tools_config["tools"].get("http_tools")
        ):
            http_tools = tools_config["tools"].get("http_tools", [])

        built_from_ids = {tool.func.__name__ for tool in self.tools}
        for http_tool_config in http_tools:
            # The http_tools of an agent that also carries custom_tool_ids are those
            # same tools expanded into its config. Building both registers the tool
            # twice under one name.
            if http_tool_config.get("name") in built_from_ids:
                logger.debug(
                    f"Skipping http_tool '{http_tool_config.get('name')}': "
                    "already built from custom_tool_ids"
                )
                continue
            self.tools.append(self._create_http_tool(http_tool_config))

        # Add exit_loop tool if specified in configuration
        if tools_config.get("enable_exit_loop", False):
            self.tools.append(self._create_exit_loop_tool())

        logger.info(f"Built {len(self.tools)} custom tools total")
        return self.tools
