test:
	pytest -q
backtest:
	python scripts/backtest.py
run:
	python -m jobradar
api:
	uvicorn jobradar.api:app --reload
