# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Test the Depth Anything Model (DAM) endpoint.

This script tests the DAM endpoint by sending images for depth estimation
and receiving depth maps in response.
"""

import argparse
import base64
import io
import json
import os
import socket
from pathlib import Path

import dns.resolver
import requests
import urllib3
from azure.identity import DefaultAzureCredential
from PIL import Image

# Disable SSL verification for corporate proxy (similar to deploy scripts)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
os.environ["AZURE_CLI_DISABLE_CONNECTION_VERIFICATION"] = "1"
os.environ["REQUESTS_CA_BUNDLE"] = ""
os.environ["CURL_CA_BUNDLE"] = ""
print("SSL verification disabled for corporate proxy")

# Configure DNS to use Google DNS servers
dns.resolver.default_resolver = dns.resolver.Resolver(configure=False)
dns.resolver.default_resolver.nameservers = ['8.8.8.8', '8.8.4.4']
dns.resolver.default_resolver.timeout = 10
dns.resolver.default_resolver.lifetime = 10
print("[DNS] Configured to use Google DNS: 8.8.8.8, 8.8.4.4")

# Monkey-patch socket.getaddrinfo to use custom DNS resolver
original_getaddrinfo = socket.getaddrinfo


def custom_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    """Custom DNS resolution using Google DNS."""
    # Skip DNS resolution for IP addresses and Azure IMDS endpoint
    if host in ['169.254.169.254', 'localhost', '127.0.0.1'] or host.replace('.', '').isdigit():
        return original_getaddrinfo(host, port, family, type, proto, flags)

    try:
        # Try to resolve using Google DNS
        answers = dns.resolver.resolve(host, 'A')
        ip = str(answers[0])
        print(f"[DNS] Resolved {host} -> {ip} (via Google DNS)")
        # Return result in getaddrinfo format
        return [(socket.AF_INET, socket.SOCK_STREAM, proto, '', (ip, port))]
    except Exception as e:
        print(f"[DNS] Google DNS resolution failed for {host}: {e}")
        # Fall back to original resolver
        return original_getaddrinfo(host, port, family, type, proto, flags)


socket.getaddrinfo = custom_getaddrinfo


def main():  # noqa: C901
    """Main function to test DAM endpoint."""
    parser = argparse.ArgumentParser(description="Test DAM endpoint with Azure ML token authentication")
    parser.add_argument(
        "--image",
        type=str,
        help="Path to image file to test. If not provided, uses first image from datasets/images/selected/",
        default=None
    )
    parser.add_argument(
        "--endpoint-name",
        type=str,
        required=True,
        help="Name of the DAM endpoint"
    )
    parser.add_argument(
        "--subscription-id",
        type=str,
        required=True,
        help="Azure subscription ID"
    )
    parser.add_argument(
        "--resource-group",
        type=str,
        required=True,
        help="Azure resource group name"
    )
    parser.add_argument(
        "--workspace-name",
        type=str,
        required=True,
        help="Azure ML workspace name"
    )
    parser.add_argument(
        "--api-key",
        type=str,
        default=None,
        help="API key for endpoint authentication (if provided, skips token retrieval)"
    )
    parser.add_argument(
        "--auth-method",
        type=str,
        choices=["token", "api-key", "entra-id"],
        default="token",
        help="Authentication method: 'token' (endpoint token), 'api-key' (requires --api-key), "
             "or 'entra-id' (Entra ID token)"
    )

    args = parser.parse_args()

    # Endpoint configuration
    ENDPOINT_NAME = args.endpoint_name
    ENDPOINT_HOST = f"{ENDPOINT_NAME}.westus2.inference.ml.azure.com"
    SCORING_URI = f"https://{ENDPOINT_HOST}/score"

    print(f"Using endpoint: {ENDPOINT_HOST}")

    # Authenticate based on selected method
    credential = DefaultAzureCredential()

    if args.auth_method == "api-key":
        # Use API key authentication
        if not args.api_key:
            print("Error: --api-key is required when using --auth-method api-key")
            exit(1)
        auth_token = args.api_key
        print("Using API key authentication")
        print(f"API key (first 30 chars): {auth_token[:30]}...")

    elif args.auth_method == "entra-id":
        # Use Entra ID (Azure AD) token for Azure ML endpoints with AMLToken auth mode
        print("Using Entra ID (Azure AD) authentication...")
        print("Note: For AMLToken endpoints, we need a workspace-scoped token from Azure ML API")

        # For AMLToken auth mode, we need to get the token from Azure ML workspace
        # This is different from the management token - it's an inference token
        # Get management token first to call Azure ML API
        mgmt_token = credential.get_token("https://management.azure.com/.default")

        # Call Azure ML REST API to get a workspace-scoped inference token
        token_url = (
            f"https://management.azure.com/subscriptions/{args.subscription_id}/"
            f"resourceGroups/{args.resource_group}/"
            f"providers/Microsoft.MachineLearningServices/"
            f"workspaces/{args.workspace_name}/"
            f"onlineEndpoints/{ENDPOINT_NAME}/"
            f"token?api-version=2024-04-01"
        )

        print("Getting workspace-scoped token from Azure ML API...")
        print(f"Token URL: {token_url}")

        token_response = requests.post(
            token_url,
            headers={"Authorization": f"Bearer {mgmt_token.token}"},
            verify=False
        )

        if token_response.status_code != 200:
            print(f"✗ Failed to get workspace token: {token_response.status_code}")
            print(f"Response: {token_response.text}")
            error_msg = f"Failed to acquire workspace-scoped token: {token_response.status_code}"
            raise ValueError(error_msg)

        token_data = token_response.json()
        auth_token = token_data["accessToken"]

        print("✓ Workspace-scoped Entra ID token retrieved successfully")
        print(f"Token type: {token_data.get('tokenType', 'Bearer')}")
        print(f"Token (first 50 chars): {auth_token[:50]}...")
        print(f"Expires at: {token_data.get('expiryTimeUtc', 'Unknown')}")
        print(f"Refresh after: {token_data.get('refreshAfterTimeUtc', 'Unknown')}")

    else:  # auth_method == "token"
        # Get endpoint-specific token using Azure ML REST API
        print("Getting endpoint-specific token via Azure ML REST API...")

        # Get Azure management token first
        mgmt_token = credential.get_token("https://management.azure.com/.default")

        # Call Azure ML REST API to get endpoint token
        token_url = (
            f"https://management.azure.com/subscriptions/{args.subscription_id}/"
            f"resourceGroups/{args.resource_group}/"
            f"providers/Microsoft.MachineLearningServices/"
            f"workspaces/{args.workspace_name}/"
            f"onlineEndpoints/{ENDPOINT_NAME}/"
            f"token?api-version=2025-09-01"
        )

        print(f"Requesting token from: {token_url}")

        token_response = requests.post(
            token_url,
            headers={"Authorization": f"Bearer {mgmt_token.token}"},
            verify=False
        )
        token_response.raise_for_status()
        token_data = token_response.json()

        auth_token = token_data["accessToken"]
        print("✓ Token retrieved successfully")
        print(f"Token type: {token_data.get('tokenType', 'Bearer')}")
        print(f"Token (first 50 chars): {auth_token[:50]}...")
        print(f"Expires at: {token_data.get('expiryTimeUtc', 'Unknown')}")
        print(f"Refresh after: {token_data.get('refreshAfterTimeUtc', 'Unknown')}")

    print(f"\nTesting endpoint: {ENDPOINT_NAME}")
    print(f"Scoring URI: {SCORING_URI}")
    print(f"Auth token: {auth_token[:30]}...")

    # Determine test image path
    if args.image:
        test_image = Path(args.image)
        if not test_image.exists():
            print(f"\n✗ Error: Image file not found: {test_image}")
            exit(1)
    else:
        # Find a test image from default directory
        test_images_dir = Path(__file__).parents[5] / "datasets" / "images" / "selected"
        test_images = (list(test_images_dir.glob("*.jpg"))
                       + list(test_images_dir.glob("*.jpeg"))
                       + list(test_images_dir.glob("*.png")))

        if not test_images:
            print(f"\n✗ No test images found in: {test_images_dir}")
            print("Please provide a test image path using --image flag")
            exit(1)

        test_image = test_images[0]

    print(f"\nUsing test image: {test_image.name}")
    print(f"Image path: {test_image}")

    # Load and resize image to avoid timeouts
    img = Image.open(test_image)
    original_size = img.size

    # Resize to max 1024 pixels on longest side
    max_size = 1024
    if max(img.size) > max_size:
        ratio = max_size / max(img.size)
        new_size = tuple(int(dim * ratio) for dim in img.size)
        img = img.resize(new_size, Image.Resampling.LANCZOS)
        print(f"Resized image from {original_size} to {img.size}")

    # Convert to bytes
    img_buffer = io.BytesIO()
    img.save(img_buffer, format='JPEG', quality=85)
    img_bytes = img_buffer.getvalue()

    # Encode to base64
    image_b64 = base64.b64encode(img_bytes).decode("utf-8")

    # Display base64 encoded image data
    print("\n[BASE64 ENCODED IMAGE]")
    print(f"Length: {len(image_b64)} characters")
    print(f"First 200 chars: {image_b64[:200]}")
    print(f"Last 200 chars: {image_b64[-200:]}")
    print("[/BASE64 ENCODED IMAGE]\n")

    # DAM expects simple image input with 'image' field
    print("Using DAM (Depth Anything Model) payload format")
    payload = {
        "image": image_b64
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}",
    }

    print("Sending request to endpoint...")
    print(f"Connecting to: {SCORING_URI}")

    try:
        # Create a session
        session = requests.Session()

        response = session.post(SCORING_URI, headers=headers, json=payload, timeout=120, verify=False)

        print("\n✓ Response received!")
        print(f"Status code: {response.status_code}")
        print(f"Response headers: {dict(response.headers)}")

        if response.status_code == 200:
            result = response.json()
            print("\n✓ Endpoint response received successfully!")
            print(f"Response type: {type(result)}")

            print("\n=== DAM Response ===")
            print(f"Response: {result}")
            if isinstance(result, str):
                print(f"\nResponse length: {len(result)} characters")
                if len(result) < 1000:
                    print(f"Full response: {result}")
                else:
                    print(f"First 500 chars: {result[:500]}")
                    print(f"Last 500 chars: {result[-500:]}")
            else:
                print(json.dumps(result, indent=2))
            print("=" * 60)
            print("\n✓ Endpoint test successful!")
            print("=" * 60)
            return
        else:
            print(f"\n✗ Request failed with status {response.status_code}")
            print(f"Response: {response.text}")
            exit(1)

    except requests.exceptions.RequestException as e:
        print(f"\n✗ Error calling endpoint: {e}")
        if hasattr(e, 'response') and e.response is not None:
            print(f"Status code: {e.response.status_code}")
            print(f"Response: {e.response.text}")
        exit(1)
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        exit(1)


if __name__ == "__main__":
    main()
