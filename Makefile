# TarTal. On native Windows use `mingw32-make <target>` (or install GNU make); in WSL/Linux use `make`.
# Recipes call only `uv`, so they work under any shell.

.PHONY: setup setup-models test test-all lint format smoke weights paper

setup:            ## core + dev deps, git hooks
	uv sync
	uv run pre-commit install

setup-models:     ## add the GPU models extra (torch CUDA, Demucs, Beat This!, Basic Pitch, chords)
	uv sync --extra models

test:             ## CPU tests (skips gpu/slow)
	uv run pytest

test-all:         ## every test including gpu/slow
	uv run pytest -m ""

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

format:
	uv run ruff check --fix .
	uv run ruff format .

weights:          ## download and checksum pretrained weights into ~/.cache/tartal
	uv run --extra models python scripts/fetch_weights.py

smoke:            ## run the 5 pretrained models on 3 songs (GPU); writes results/01-setup/smoke.md
	uv run --extra models python scripts/smoke_models.py --out results/01-setup/smoke.md

paper:
	@echo "paper/ arrives in stage 14"
