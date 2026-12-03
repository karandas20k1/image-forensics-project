"""Small U-Net architecture trained from random initialization for the project."""

import torch
from torch import nn
from torch.nn import functional as functional

MODEL_BASE_CHANNELS = 16


class DoubleConv(nn.Module):
    def __init__(self, input_channels: int, output_channels: int):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Conv2d(input_channels, output_channels, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(output_channels),
            nn.ReLU(inplace=True),
            nn.Conv2d(output_channels, output_channels, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(output_channels),
            nn.ReLU(inplace=True),
        )

    def forward(self, inputs):
        return self.layers(inputs)


class ManipulationUNet(nn.Module):
    """Predict a pixel-level review map; this is not a verdict of authenticity."""

    def __init__(self, base_channels=8, highpass_scales=None):
        super().__init__()
        c = base_channels
        self.highpass_scales = tuple(highpass_scales) if highpass_scales is not None else (3,)
        self.pool = nn.MaxPool2d(2)
        # RGB plus one RGB high-frequency residual for each selected scale.
        self.encoder1 = DoubleConv(3 * (1 + len(self.highpass_scales)), c)
        self.encoder2 = DoubleConv(c, 2 * c)
        self.encoder3 = DoubleConv(2 * c, 4 * c)
        self.bottleneck = DoubleConv(4 * c, 8 * c)
        self.up3 = nn.ConvTranspose2d(8 * c, 4 * c, kernel_size=2, stride=2)
        self.decoder3 = DoubleConv(8 * c, 4 * c)
        self.up2 = nn.ConvTranspose2d(4 * c, 2 * c, kernel_size=2, stride=2)
        self.decoder2 = DoubleConv(4 * c, 2 * c)
        self.up1 = nn.ConvTranspose2d(2 * c, c, kernel_size=2, stride=2)
        self.decoder1 = DoubleConv(2 * c, c)
        self.output = nn.Conv2d(c, 1, kernel_size=1)

    def forward(self, inputs):
        high_frequency = [
            inputs - functional.avg_pool2d(inputs, kernel_size=scale, stride=1, padding=scale // 2)
            for scale in self.highpass_scales
        ]
        first = self.encoder1(torch.cat((inputs, *high_frequency), dim=1))
        second = self.encoder2(self.pool(first))
        third = self.encoder3(self.pool(second))
        center = self.bottleneck(self.pool(third))
        decoded = self.decoder3(torch.cat((self.up3(center), third), dim=1))
        decoded = self.decoder2(torch.cat((self.up2(decoded), second), dim=1))
        decoded = self.decoder1(torch.cat((self.up1(decoded), first), dim=1))
        return self.output(decoded)


def build_model(base_channels=MODEL_BASE_CHANNELS, highpass_scales=None) -> ManipulationUNet:
    """Create a model with freshly initialized weights (no pretrained weights)."""
    return ManipulationUNet(base_channels=base_channels, highpass_scales=highpass_scales)
