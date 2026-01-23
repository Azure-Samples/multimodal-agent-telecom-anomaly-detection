# MCP Function Blueprints

This directory contains modular blueprints for organizing MCP (Model Context Protocol) tools by functionality.

## Structure

Each blueprint is a separate file containing a single MCP tool, promoting maximum modularity and allowing
independent development and testing of each tool.

## Available Blueprints

### `hello_tool.py`

Simple greeting tool for testing MCP connectivity.

**Tool:**

- `hello_mcp` - Returns a greeting message to verify MCP is working

### `snippet_tool.py`

Code snippet logging tool for saving and documenting code snippets.

**Tool:**

- `log_snippet` - Log code snippets with name and content

### `anomaly_tools.py`

Tools specific to anomaly detection operations.

**Tools:**

- `get_anomaly_summary` - Retrieve summary of recent anomaly detections (placeholder)

## Creating a New Blueprint

1. Create a new Python file in this directory (e.g., `my_tools.py`)
1. Import required modules and create a blueprint:

   ```python
   """My custom tools blueprint."""
   import azure.functions as func

   bp = func.Blueprint()
   ```

1. Define MCP tools using the `@bp.generic_trigger` decorator:

   ```python
   @bp.generic_trigger(
       arg_name="context",
       type="mcpToolTrigger",
       toolName="my_tool",
       description="Description of my tool.",
       toolProperties="[]",
   )
   def my_tool(context) -> str:
       \"\"\"Tool documentation.

       Args:
           context: The trigger context.

       Returns:
           Tool response.
       \"\"\"
       return "Tool result"
   ```

1. Register the blueprint in `function_app.py`:

   ```python
   from blueprints import my_tools
   app.register_functions(my_tools.bp)
   ```

## Benefits of Blueprint Organization

- **Modularity**: Organize tools by domain or functionality
- **Team collaboration**: Multiple developers can work on different blueprints independently
- **Code reusability**: Share common utilities across blueprints
- **Maintainability**: Easier to locate and update specific tool categories
- **Testing**: Test blueprints in isolation before integrating

## References

- [Azure Functions Blueprints Documentation](https://learn.microsoft.com/azure/azure-functions/functions-reference-python#blueprints)
- [MCP Extension for Azure Functions](https://learn.microsoft.com/azure/azure-functions/functions-bindings-mcp)
