# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tool property model for defining MCP tool parameters."""

from pydantic import BaseModel, Field, ConfigDict


class ToolProperty(BaseModel):
    """Pydantic model for defining MCP tool properties with metadata.

    This model provides a structured way to define tool parameters for
    Model Context Protocol (MCP) tools, including type information and
    human-readable descriptions with validation.

    Attributes:
        property_name: Name of the property.
        property_type: Type of the property (e.g., 'string', 'number', 'boolean').
        description: Human-readable description of the property.
        required: Whether the property is required.

    Example:
        >>> prop = ToolProperty(property_name="username", property_type="string",
        ...                     description="The user's name", required=True)
        >>> prop.model_dump(by_alias=True)
        {'propertyName': 'username', 'propertyType': 'string',
         'description': "The user's name", 'required': True}
    """

    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "example": {
                "property_name": "username",
                "property_type": "string",
                "description": "The user's name",
                "required": True
            }
        }
    )

    property_name: str = Field(
        ...,
        min_length=1,
        description="Name of the property",
        alias="propertyName"
    )
    property_type: str = Field(
        ...,
        min_length=1,
        description="Type of the property",
        alias="propertyType"
    )
    description: str = Field(
        ...,
        min_length=1,
        description="Description of the property"
    )
    required: bool = Field(
        ...,
        description="Whether the property is required"
    )
