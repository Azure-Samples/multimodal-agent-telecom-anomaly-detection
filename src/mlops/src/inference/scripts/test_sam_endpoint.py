# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Test the SAM endpoint with aml_token authentication."""

import argparse
import base64
import json
import os
import socket
from pathlib import Path

import certifi
import dns.resolver
import requests
from azure.identity import DefaultAzureCredential

# Configure SSL certificates for corporate networks
os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()
print(f"SSL Certificate: {certifi.where()}")

# Configure DNS to use Google DNS servers
dns.resolver.default_resolver = dns.resolver.Resolver(configure=False)
dns.resolver.default_resolver.nameservers = ['8.8.8.8', '8.8.4.4']
dns.resolver.default_resolver.timeout = 10
dns.resolver.default_resolver.lifetime = 10
print("[DNS] Configured to use Google DNS: 8.8.8.8, 8.8.4.4")

# Monkey-patch socket.getaddrinfo to use our custom DNS resolver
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
    """Main function to test SAM endpoint."""
    parser = argparse.ArgumentParser(description="Test SAM endpoint with Azure ML token authentication")
    parser.add_argument(
        "--image",
        type=str,
        help="Path to image file to test. If not provided, uses first image from datasets/images/selected/",
        default=None
    )
    parser.add_argument(
        "--endpoint-name",
        type=str,
        default="sam-endpoint",
        help="Name of the SAM endpoint (default: sam-endpoint)"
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

    args = parser.parse_args()

    # Endpoint configuration
    ENDPOINT_NAME = args.endpoint_name
    ENDPOINT_HOST = f"{ENDPOINT_NAME}.westus2.inference.ml.azure.com"
    SCORING_URI = f"https://{ENDPOINT_HOST}/score"

    print(f"Using endpoint: {ENDPOINT_HOST}")

    # Get endpoint-specific token using Azure ML REST API
    print("Getting endpoint-specific token via Azure ML REST API...")
    credential = DefaultAzureCredential()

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

    # Disable SSL warnings for corporate network
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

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

    # Encode image
    with open(test_image, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("utf-8")

    # Display base64 encoded image data
    print("\n[BASE64 ENCODED IMAGE]")
    print(f"Length: {len(image_b64)} characters")
    print(f"First 200 chars: {image_b64[:200]}")
    print(f"Last 200 chars: {image_b64[-200:]}")
    print("[/BASE64 ENCODED IMAGE]\n")

    # SAM expects specific input format with all required fields
    # Schema: image, input_points, input_boxes, input_labels, multimask_output
    payload = {
        "input_data": {
            "columns": ["image", "input_points", "input_boxes", "input_labels", "multimask_output"],
            "data": [[image_b64, "[]", "[]", "[]", True]]
        }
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
            print("\n✓ SAM Segmentation successful!")
            print(f"Response type: {type(result)}")

            # Parse SAM response structure
            # Expected: [{"response": {"predictions": [{"masks_per_prediction": [...]}]}}]
            if isinstance(result, list) and len(result) > 0:
                response_obj = result[0]

                if isinstance(response_obj, dict) and "response" in response_obj:
                    predictions = response_obj["response"].get("predictions", [])

                    if predictions and len(predictions) > 0:
                        masks_per_pred = predictions[0].get("masks_per_prediction", [])
                        num_masks = len(masks_per_pred)

                        print(f"\n✓ Generated {num_masks} mask(s)")

                        # Show summary of each mask
                        for i, mask_data in enumerate(masks_per_pred[:5]):  # Show first 5 masks
                            print(f"\nMask {i+1}:")

                            # Get mask properties
                            if isinstance(mask_data, dict):
                                if "encoded_binary_mask" in mask_data:
                                    mask_str = mask_data["encoded_binary_mask"]
                                    print(f"  Encoded mask length: {len(mask_str)} chars")
                                    print("  Mask format: PNG (base64 encoded)")

                                if "score" in mask_data:
                                    print(f"  Score: {mask_data['score']:.4f}")

                                if "area" in mask_data:
                                    print(f"  Area: {mask_data['area']} pixels")

                        if num_masks > 5:
                            print(f"\n... and {num_masks - 5} more mask(s)")
                    else:
                        print("\n✓ Response received but no predictions found")
                        print(f"Response structure: {json.dumps(result, indent=2)[:500]}")

            print("\n" + "=" * 60)
            print("✓ Endpoint test successful!")
            print("=" * 60)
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
