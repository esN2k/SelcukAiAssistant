# Selçuk AI Assistant

An assistant that answers questions about Selçuk University in Turkish and English. It looks for relevant passages in university documents, passes them to a language model that runs on your own machine, and returns the answer with the names of the source files.

Status: graduation project at Selçuk University, Computer Engineering (2025-2026). It runs on your own computer and has no public demo.

Two students built it. I wrote the backend, the document search, the API and the data collection scripts. My classmate built the Flutter app. I used AI coding tools heavily for the code.

## How it works

1. `backend/setup_rag_from_existing_data.py` splits the documents into chunks and embeds them with the LaBSE model.
2. The vectors are stored in a FAISS index.
3. For each question, the FastAPI backend searches the chunks by meaning (FAISS) and by keyword (BM25), and adds the best ones to the prompt. Unreadable PDF content, repeated menus and our own project reports are left out of the search.
4. Ollama generates the answer. A Hugging Face model can be used instead.
5. `backend/critical_facts.py` holds a short list of fixed facts, such as the city and the founding year. Questions about these are answered from the list, and an answer that contradicts it is corrected.

The Flutter app has voice input, conversation export, a model picker, and Turkish and English interfaces. The app can use Appwrite if you configure it.

## Running it

You need Python 3.12, Flutter (stable) and [Ollama](https://ollama.com/download).

Backend:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # then set OLLAMA_MODEL to a model you have pulled
uvicorn main:app --reload --port 8000
```

App, from the repository root:

```bash
cp .env.example .env           # BACKEND_URL points to the backend
flutter pub get
flutter run
```

[INSTALL.md](INSTALL.md) has the full steps in Turkish, including the Hugging Face setup.

## Main endpoints

| Endpoint | Purpose |
| --- | --- |
| `POST /chat` | Answer a question |
| `POST /chat/stream` | Same, sent as server-sent events |
| `GET /models` | List available models |
| `GET /rag/status` | State of the document index |
| `GET /health` | Health check |

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q -m "not canli"
```

The tests marked `canli` need a running Ollama server.

Run `flutter test` in the repository root for the app.

## How well the search works

`backend/evaluation/arama_olcumu.py` asks 40 questions and checks where the right passage comes up. It needs the packages in `requirements-rag-improved.txt` and downloads the LaBSE model on the first run.

| Right passage | Before the cleanup | After |
| --- | --- | --- |
| In the first 3 results | 15 of 40 | 21 of 40 |
| In the first 5 results | 17 of 40 | 25 of 40 |

The questions were written from the documents, and some settings were chosen with the same questions, so real use may give different numbers. The test does not cover the final answer.

## Limits

The model can still give wrong answers, even when it finds the right document. The university data was collected in 2025-2026 and is not updated automatically on your machine, so check dates and rules on [selcuk.edu.tr](https://www.selcuk.edu.tr).

## License

MIT, see [LICENSE](LICENSE). Contributors are listed in [CONTRIBUTORS.md](CONTRIBUTORS.md).
