.PHONY: test bench index

test:
	python3 -m pytest -q

bench:
	python3 race.py

index:
	python3 ast_index.py .
