# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Flexible depth estimation model based on DepthAnythingV2.

This module provides a modified version of DepthAnythingV2 that accepts
max_depth as a method parameter instead of an instance variable, enabling
dynamic depth range configuration.
"""
import torch
import torch.nn.functional as F
from depth_anything_v2.dpt import DepthAnythingV2


class FlexibleDepthAnythingV2(DepthAnythingV2):
    """DepthAnythingV2 with max_depth as a method parameter instead of instance variable."""

    def __init__(
        self, encoder="vitb", features=256, out_channels=[256, 512, 1024, 1024], use_bn=False, use_clstoken=False
    ):
        """Initialize FlexibleDepthAnythingV2 model.

        Args:
            encoder: Encoder architecture type (default: "vitb").
            features: Number of features (default: 256).
            out_channels: Output channels for each layer (default: [256, 512, 1024, 1024]).
            use_bn: Whether to use batch normalization (default: False).
            use_clstoken: Whether to use class token (default: False).
        """
        # Call parent __init__ with a dummy max_depth (won't be used)
        super().__init__(
            encoder=encoder,
            features=features,
            out_channels=out_channels,
            use_bn=use_bn,
            use_clstoken=use_clstoken,
            max_depth=1.0,  # Dummy value, ignored in our forward method
        )

    def forward(self, x, max_depth=40.0):
        """Forward pass with max_depth as parameter.

        Args:
            x: Input tensor
            max_depth: Maximum depth value for scaling (default: 40.0)

        Returns:
            Depth map tensor
        """
        patch_h, patch_w = x.shape[-2] // 14, x.shape[-1] // 14

        features = self.pretrained.get_intermediate_layers(
            x, self.intermediate_layer_idx[self.encoder], return_class_token=True
        )

        depth = self.depth_head(features, patch_h, patch_w) * max_depth

        return depth.squeeze(1)

    @torch.no_grad()
    def infer_image(self, raw_image, input_size=518, max_depth=40.0):
        """Infer depth from image with configurable max_depth.

        Args:
            raw_image: Input image (BGR format)
            input_size: Input size for the model (default: 518)
            max_depth: Maximum depth value for scaling (default: 40.0)

        Returns:
            Depth map as numpy array
        """
        image, (h, w) = self.image2tensor(raw_image, input_size)

        depth = self.forward(image, max_depth=max_depth)

        depth = F.interpolate(depth[:, None], (h, w), mode="bilinear", align_corners=True)[0, 0]

        return depth.cpu().numpy()
