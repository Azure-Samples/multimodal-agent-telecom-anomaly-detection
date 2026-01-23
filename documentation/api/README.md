# API Documentation

This directory contains HTTP test files for testing API services in the project.

## Files

- `agent_app.http` - HTTP tests for the Agent App Azure Functions service
- `README.md` - This file

## Usage

### Prerequisites

Install the [REST Client](https://marketplace.visualstudio.com/items?itemName=humao.rest-client) extension for VS Code.

### How to Use

1. **Open an `.http` file** in VS Code
1. **Start the service** locally (see service-specific README)
1. **Click "Send Request"** above any `###` separator
1. **View response** in a new tab

### Variables

Each `.http` file defines variables at the top for different environments:

```http
@baseUrl = http://localhost:7071
@contentType = application/json
```

## Service Documentation

For detailed API endpoint documentation, parameters, and responses, see the service-specific README files:

- **Agent App**: See [Agent App README](../../src/agent_app/README.md) for:
  - Endpoint descriptions
  - Request/response contracts
  - Configuration requirements
  - How to start the service

## Best Practices

1. **Keep secrets out of files** - use variables and environment-specific configs
1. **Test locally first** before testing against production
1. **Document expected responses** in comments for new tests
1. **Include validation tests** for error cases

## References

- [REST Client Documentation](https://github.com/Huachao/vscode-restclient)
- [Project README](../../README.md)
- [Agent App README](../../src/agent_app/README.md)
