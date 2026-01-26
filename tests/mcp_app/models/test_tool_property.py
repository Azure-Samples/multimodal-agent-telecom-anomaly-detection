# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for ToolProperty Pydantic model."""

import pytest
from pydantic import ValidationError

from mcp_app.models.tool_property import ToolProperty


class TestToolProperty:
    """Test suite for ToolProperty Pydantic model."""

    def test_initialization_with_snake_case(self):
        """Test that ToolProperty initializes with snake_case attributes."""
        prop = ToolProperty(
            property_name="username",
            property_type="string",
            description="The user's name",
            required=True
        )
        assert prop.property_name == "username"
        assert prop.property_type == "string"
        assert prop.description == "The user's name"
        assert prop.required is True

    def test_initialization_with_camelCase_aliases(self):
        """Test that ToolProperty accepts camelCase field names via aliases."""
        prop = ToolProperty(
            propertyName="username",
            propertyType="string",
            description="The user's name",
            required=False
        )
        assert prop.property_name == "username"
        assert prop.property_type == "string"
        assert prop.description == "The user's name"
        assert prop.required is False

    def test_model_dump_default(self):
        """Test that model_dump() returns snake_case by default."""
        prop = ToolProperty(
            property_name="age",
            property_type="number",
            description="User age in years",
            required=True
        )
        result = prop.model_dump()

        assert isinstance(result, dict)
        assert result["property_name"] == "age"
        assert result["property_type"] == "number"
        assert result["description"] == "User age in years"
        assert result["required"] is True

    def test_model_dump_with_alias(self):
        """Test that model_dump(by_alias=True) returns camelCase for MCP."""
        prop = ToolProperty(
            property_name="age",
            property_type="number",
            description="User age in years",
            required=False
        )
        result = prop.model_dump(by_alias=True)

        assert isinstance(result, dict)
        assert result["propertyName"] == "age"
        assert result["propertyType"] == "number"
        assert result["description"] == "User age in years"
        assert result["required"] is False
        # Verify snake_case keys are not present when using aliases
        assert "property_name" not in result
        assert "property_type" not in result

    def test_model_dump_has_all_keys(self):
        """Test that model_dump() includes all required keys."""
        prop = ToolProperty(
            property_name="test",
            property_type="string",
            description="test description",
            required=True
        )
        result = prop.model_dump(by_alias=True)

        assert "propertyName" in result
        assert "propertyType" in result
        assert "description" in result
        assert "required" in result

    def test_multiple_properties(self):
        """Test creating multiple ToolProperty instances."""
        prop1 = ToolProperty(
            property_name="name",
            property_type="string",
            description="Name field",
            required=True
        )
        prop2 = ToolProperty(
            property_name="count",
            property_type="number",
            description="Count field",
            required=False
        )

        assert prop1.property_name != prop2.property_name
        assert prop1.property_type != prop2.property_type

        dict1 = prop1.model_dump(by_alias=True)
        dict2 = prop2.model_dump(by_alias=True)
        assert dict1 != dict2

    def test_validation_requires_all_fields(self):
        """Test that Pydantic validation requires all fields."""
        with pytest.raises(ValidationError):
            ToolProperty(property_name="test")  # Missing required fields

    def test_validation_rejects_empty_strings(self):
        """Test that Pydantic validation rejects empty strings."""
        with pytest.raises(ValidationError):
            ToolProperty(
                property_name="",
                property_type="string",
                description="Test",
                required=True
            )

    def test_model_dump_json(self):
        """Test that Pydantic's model_dump_json() method works."""
        prop = ToolProperty(
            property_name="test",
            property_type="string",
            description="Test property",
            required=True
        )
        json_str = prop.model_dump_json()

        assert isinstance(json_str, str)
        assert "test" in json_str
        assert "string" in json_str
        assert "true" in json_str  # Boolean serialized as lowercase

    def test_model_dump_json_with_alias(self):
        """Test that model_dump_json with aliases produces camelCase JSON."""
        prop = ToolProperty(
            property_name="test",
            property_type="string",
            description="Test property",
            required=False
        )
        json_str = prop.model_dump_json(by_alias=True)

        assert isinstance(json_str, str)
        assert "propertyName" in json_str
        assert "propertyType" in json_str
        assert "false" in json_str  # Boolean serialized as lowercase
        # Should not have snake_case in aliased JSON
        assert "property_name" not in json_str
        assert "property_type" not in json_str

    def test_boolean_serialization_lowercase(self):
        """Test that boolean values are serialized as lowercase true/false."""
        prop_true = ToolProperty(
            property_name="test1",
            property_type="string",
            description="Test",
            required=True
        )
        prop_false = ToolProperty(
            property_name="test2",
            property_type="string",
            description="Test",
            required=False
        )

        json_true = prop_true.model_dump_json()
        json_false = prop_false.model_dump_json()

        # Verify lowercase boolean values in JSON
        assert "true" in json_true
        assert "True" not in json_true  # Python boolean should not appear
        assert "false" in json_false
        assert "False" not in json_false  # Python boolean should not appear
