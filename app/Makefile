.PHONY: init sync bleed browse autofill desktop-tool-venv desktop-autofill

DESKTOP_TOOL_DIR := vendor/mpc-autofill/desktop-tool
DESKTOP_TOOL_PY := $(DESKTOP_TOOL_DIR)/.venv/bin/python
PRINT_DIR := $(abspath ../output/print)

init:
	uv venv

sync:
	uv sync

bleed:
	uv run tools/add-bleed.py $(ORDER)

browse:
	cd card-browser && uv run --project .. uvicorn app:app --reload --port 1111

autofill:
	uv run tools/order-to-csv.py $(ORDER) -o card-browser/orders/$(ORDER).csv
	cd vendor/mpc-autofill/frontend && npm run dev

desktop-tool-venv: $(DESKTOP_TOOL_PY)

$(DESKTOP_TOOL_PY): $(DESKTOP_TOOL_DIR)/requirements.txt
	python3 -m venv $(DESKTOP_TOOL_DIR)/.venv
	$(DESKTOP_TOOL_DIR)/.venv/bin/pip install -r $(DESKTOP_TOOL_DIR)/requirements.txt

desktop-autofill: desktop-tool-venv
	@test -f $(PRINT_DIR)/cards.xml || (echo "Expected $(PRINT_DIR)/cards.xml. Export cards.xml from MPC Autofill into print/ first." && exit 1)
	cd $(DESKTOP_TOOL_DIR) && .venv/bin/python autofill.py --directory $(PRINT_DIR) $(AUTOFILL_ARGS)
