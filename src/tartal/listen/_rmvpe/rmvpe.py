# Copyright (c) the RMVPE authors (https://github.com/Dream-High/RMVPE, commit a6db1cd).
# Licensed under the Apache License, Version 2.0 (the "License"); you may not use this file
# except in compliance with the License. You may obtain a copy of the License at
#     http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software distributed under the
# License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND.
#
# Modified for TarTal (2026): minimal inference only; n_mels is a parameter (the widely used
# rmvpe.pt checkpoint has 128 mels); the TimbreFilter-free DeepUnet0 path; mel computed with
# torch.stft outside the network; training/dataset code removed.
"""Minimal vendored RMVPE: vocal pitch estimation (360 bins, 20 cents each, from ~31 Hz)."""

from __future__ import annotations

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

SAMPLE_RATE = 16000
N_CLASS = 360
CENTS_OFFSET = 1997.3794084376191  # cents of bin 0 (relative to 10 Hz)


class ConvBlockRes(nn.Module):
    def __init__(self, in_channels, out_channels, momentum=0.01):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, (3, 3), (1, 1), (1, 1), bias=False),
            nn.BatchNorm2d(out_channels, momentum=momentum),
            nn.ReLU(),
            nn.Conv2d(out_channels, out_channels, (3, 3), (1, 1), (1, 1), bias=False),
            nn.BatchNorm2d(out_channels, momentum=momentum),
            nn.ReLU(),
        )
        self.is_shortcut = in_channels != out_channels
        if self.is_shortcut:
            self.shortcut = nn.Conv2d(in_channels, out_channels, (1, 1))

    def forward(self, x):
        return self.conv(x) + (self.shortcut(x) if self.is_shortcut else x)


class ResEncoderBlock(nn.Module):
    def __init__(self, in_channels, out_channels, kernel_size, n_blocks=1, momentum=0.01):
        super().__init__()
        self.n_blocks = n_blocks
        self.conv = nn.ModuleList([ConvBlockRes(in_channels, out_channels, momentum)])
        for _ in range(n_blocks - 1):
            self.conv.append(ConvBlockRes(out_channels, out_channels, momentum))
        self.kernel_size = kernel_size
        if kernel_size is not None:
            self.pool = nn.AvgPool2d(kernel_size=kernel_size)

    def forward(self, x):
        for i in range(self.n_blocks):
            x = self.conv[i](x)
        if self.kernel_size is not None:
            return x, self.pool(x)
        return x


class ResDecoderBlock(nn.Module):
    def __init__(self, in_channels, out_channels, stride, n_blocks=1, momentum=0.01):
        super().__init__()
        out_padding = (0, 1) if stride == (1, 2) else (1, 1)
        self.n_blocks = n_blocks
        self.conv1 = nn.Sequential(
            nn.ConvTranspose2d(in_channels, out_channels, (3, 3), stride, (1, 1),
                               output_padding=out_padding, bias=False),
            nn.BatchNorm2d(out_channels, momentum=momentum),
            nn.ReLU(),
        )
        self.conv2 = nn.ModuleList([ConvBlockRes(out_channels * 2, out_channels, momentum)])
        for _ in range(n_blocks - 1):
            self.conv2.append(ConvBlockRes(out_channels, out_channels, momentum))

    def forward(self, x, concat_tensor):
        x = torch.cat((self.conv1(x), concat_tensor), dim=1)
        for i in range(self.n_blocks):
            x = self.conv2[i](x)
        return x


class Encoder(nn.Module):
    def __init__(self, in_channels, in_size, n_encoders, kernel_size, n_blocks, out_channels=16,
                 momentum=0.01):
        super().__init__()
        self.n_encoders = n_encoders
        self.bn = nn.BatchNorm2d(in_channels, momentum=momentum)
        self.layers = nn.ModuleList()
        for _ in range(n_encoders):
            self.layers.append(ResEncoderBlock(in_channels, out_channels, kernel_size, n_blocks,
                                               momentum=momentum))
            in_channels = out_channels
            out_channels *= 2
            in_size //= 2
        self.out_size = in_size
        self.out_channel = out_channels

    def forward(self, x):
        concat_tensors = []
        x = self.bn(x)
        for i in range(self.n_encoders):
            skip, x = self.layers[i](x)
            concat_tensors.append(skip)
        return x, concat_tensors


class Intermediate(nn.Module):
    def __init__(self, in_channels, out_channels, n_inters, n_blocks, momentum=0.01):
        super().__init__()
        self.n_inters = n_inters
        self.layers = nn.ModuleList([ResEncoderBlock(in_channels, out_channels, None, n_blocks,
                                                     momentum)])
        for _ in range(n_inters - 1):
            self.layers.append(ResEncoderBlock(out_channels, out_channels, None, n_blocks,
                                               momentum))

    def forward(self, x):
        for i in range(self.n_inters):
            x = self.layers[i](x)
        return x


class Decoder(nn.Module):
    def __init__(self, in_channels, n_decoders, stride, n_blocks, momentum=0.01):
        super().__init__()
        self.layers = nn.ModuleList()
        self.n_decoders = n_decoders
        for _ in range(n_decoders):
            out_channels = in_channels // 2
            self.layers.append(ResDecoderBlock(in_channels, out_channels, stride, n_blocks,
                                               momentum))
            in_channels = out_channels

    def forward(self, x, concat_tensors):
        for i in range(self.n_decoders):
            x = self.layers[i](x, concat_tensors[-1 - i])
        return x


class DeepUnet0(nn.Module):
    def __init__(self, kernel_size, n_blocks, n_mels, en_de_layers=5, inter_layers=4,
                 in_channels=1, en_out_channels=16):
        super().__init__()
        self.encoder = Encoder(in_channels, n_mels, en_de_layers, kernel_size, n_blocks,
                               en_out_channels)
        self.intermediate = Intermediate(self.encoder.out_channel // 2, self.encoder.out_channel,
                                         inter_layers, n_blocks)
        self.decoder = Decoder(self.encoder.out_channel, en_de_layers, kernel_size, n_blocks)

    def forward(self, x):
        x, concat_tensors = self.encoder(x)
        x = self.intermediate(x)
        return self.decoder(x, concat_tensors)


class BiGRU(nn.Module):
    def __init__(self, input_features, hidden_features, num_layers):
        super().__init__()
        self.gru = nn.GRU(input_features, hidden_features, num_layers=num_layers,
                          batch_first=True, bidirectional=True)

    def forward(self, x):
        return self.gru(x)[0]


class E2E0(nn.Module):
    """Mel (B, n_mels, T) -> salience (B, T, 360)."""

    def __init__(self, n_blocks=4, n_gru=1, kernel_size=(2, 2), n_mels=128, en_de_layers=5,
                 inter_layers=4, in_channels=1, en_out_channels=16):
        super().__init__()
        self.unet = DeepUnet0(kernel_size, n_blocks, n_mels, en_de_layers, inter_layers,
                              in_channels, en_out_channels)
        self.cnn = nn.Conv2d(en_out_channels, 3, (3, 3), padding=(1, 1))
        self.fc = nn.Sequential(
            BiGRU(3 * n_mels, 256, n_gru),
            nn.Linear(512, N_CLASS),
            nn.Dropout(0.25),
            nn.Sigmoid(),
        )

    def forward(self, mel):
        x = mel.transpose(-1, -2).unsqueeze(1)
        x = self.cnn(self.unet(x)).transpose(1, 2).flatten(-2)
        return self.fc(x)


class MelSpectrogram(nn.Module):
    """Log-mel front end (htk mel, hann window, centred STFT)."""

    def __init__(self, n_mels=128, sample_rate=SAMPLE_RATE, n_fft=1024, hop_length=160,
                 fmin=30.0, fmax=8000.0):
        super().__init__()
        from librosa.filters import mel

        basis = mel(sr=sample_rate, n_fft=n_fft, n_mels=n_mels, fmin=fmin, fmax=fmax, htk=True)
        self.register_buffer("mel_basis", torch.from_numpy(basis).float(), persistent=False)
        self.register_buffer("window", torch.hann_window(n_fft), persistent=False)
        self.n_fft = n_fft
        self.hop_length = hop_length

    def forward(self, audio):
        spec = torch.stft(audio, self.n_fft, hop_length=self.hop_length, win_length=self.n_fft,
                          window=self.window, center=True, return_complex=True)
        mel = torch.matmul(self.mel_basis, spec.abs())
        return torch.log(torch.clamp(mel, min=1e-5))


def salience_to_cents(salience: np.ndarray, threshold: float = 0.03) -> np.ndarray:
    """Weighted average of the 9 bins around the argmax; 0 where max salience <= threshold."""
    cents_map = np.pad(np.linspace(0, 7180, N_CLASS) + CENTS_OFFSET, (4, 4))
    center = np.argmax(salience, axis=1) + 4
    sal = np.pad(salience, ((0, 0), (4, 4)))
    idx = center[:, None] + np.arange(-4, 5)[None, :]
    win = np.take_along_axis(sal, idx, axis=1)
    cents = (win * cents_map[idx]).sum(1) / np.maximum(win.sum(1), 1e-9)
    cents[salience.max(axis=1) <= threshold] = 0.0
    return cents


class RMVPE:
    """Load a checkpoint and estimate f0 (Hz, 0 = unvoiced) every 10 ms on 16 kHz mono audio."""

    def __init__(self, weights_path, device="cpu", n_mels=128):
        self.device = torch.device(device)
        self.model = E2E0(n_mels=n_mels)
        state = torch.load(weights_path, map_location="cpu", weights_only=True)
        self.model.load_state_dict(state, strict=True)
        self.model.eval().to(self.device)
        self.mel = MelSpectrogram(n_mels=n_mels).to(self.device)

    @torch.no_grad()
    def salience(self, audio_16k: np.ndarray, chunk_s: float = 30.0) -> np.ndarray:
        """(T, 360) salience; processed in chunks to bound GPU memory."""
        out = []
        step = int(chunk_s * SAMPLE_RATE)
        for start in range(0, max(len(audio_16k), 1), step):
            seg = torch.from_numpy(np.ascontiguousarray(audio_16k[start:start + step],
                                                        dtype=np.float32)).to(self.device)
            mel = self.mel(seg.unsqueeze(0))
            n = mel.shape[-1]
            pad = 32 * ((n - 1) // 32 + 1) - n
            if pad:
                mel = F.pad(mel, (0, pad), mode="constant", value=float(np.log(1e-5)))
            sal = self.model(mel)[0, :n]
            # chunks are 30 s = 3000 hops; drop the extra centred frame except on the last chunk
            if start + step < len(audio_16k):
                sal = sal[: step // self.mel.hop_length]
            out.append(sal.float().cpu().numpy())
        return np.concatenate(out, axis=0)

    def f0(self, audio_16k: np.ndarray, threshold: float = 0.03) -> np.ndarray:
        cents = salience_to_cents(self.salience(audio_16k), threshold)
        hz = 10.0 * 2.0 ** (cents / 1200.0)
        hz[cents == 0] = 0.0
        return hz
