.PHONY: setup backend frontend test sample docker
setup:
	python -m venv .venv && . .venv/bin/activate && pip install -r backend/requirements.txt && cd frontend && npm install
backend:
	cd backend && uvicorn app.main:app --reload --port 8000
frontend:
	cd frontend && npm install && npm run dev
test:
	cd backend && python -m pytest tests -q && cd .. && python scripts/evaluate_chatbot.py
sample:
	python data/sample/generate_samples.py
docker:
	docker compose up --build
