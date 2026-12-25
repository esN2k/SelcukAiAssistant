# Selçuk AI Assistant

An assistant that answers questions about Selçuk University in Turkish and English. It looks for relevant passages in university documents, passes them to a language model that runs on your own machine, and returns the answer with the names of the source files.

Status: graduation project at Selçuk University, Computer Engineering (2025-2026). It runs on your own computer and has no public demo.

Two students built it. I wrote the backend, the document search, the API and the data collection scripts. My classmate built the Flutter app. I used AI coding tools heavily for the code.

## How it works

1. `backend/setup_rag_from_existing_data.py` splits the documents into chunks and embeds them with the LaBSE model.
2. The vectors are stored in a FAISS index.
3. For each question, the FastAPI backend searches the chunks by meaning (FAISS) and by keyword (BM25). A reranker model then compares the 20 best candidates with the question, and the ones that fit go into the prompt. Unreadable PDF content, repeated menus and our own project reports are left out of the search.
4. Ollama generates the answer. A Hugging Face model can be used instead.
5. If the answer has a number, link or e-mail address that is not in the passages, the closest passage is shown in its place. This check is on in strict mode, which is the default.
6. `backend/critical_facts.py` holds a short list of fixed facts, such as the city and the founding year. Questions about these are answered from the list, and an answer that contradicts it is corrected.

The Flutter app has voice input, conversation export, a model picker, and Turkish and English interfaces. The app can use Appwrite if you configure it.

## Running it

You need Python 3.12, Flutter (stable) and [Ollama](https://ollama.com/download).

Backend:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # then set OLLAMA_MODEL=qwen3.5:4b
ollama pull qwen3.5:4b
uvicorn main:app --reload --port 8000
```

App, from the repository root:

```bash
cp .env.example .env           # BACKEND_URL points to the backend
flutter pub get
flutter run
```

The first run downloads the embedding and reranker models from Hugging Face, so it takes longer. [INSTALL.md](INSTALL.md) has the full steps in Turkish, including the Hugging Face setup.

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

## How often it gets the right answer

`backend/evaluation/yanit_olcumu.py` sends 72 questions to a running server and checks the answers. 60 of them have an answer in the documents. The other 12 do not, and the right reply there is that the sources do not say.

| | Right answer (60 questions) | Says it does not know (12 questions) |
| --- | --- | --- |
| Old code, Turkcell-LLM-7b | 16 | 5 |
| New code, Turkcell-LLM-7b | 38 | 6 |
| New code, qwen3.5:4b | 45 | 12 |

With qwen3.5:4b, most of the 15 misses were "not in the documents" replies. Turkcell-LLM-7b gave a wrong answer more often.

Each question was asked once, on a machine without a graphics card. Answers are matched by pattern, so one counted as right can still have a mistake in the rest of the text. The questions were written from the documents with an AI tool. Some settings were chosen by looking at 40 of the answerable questions and the 12 unanswerable ones, so real use may give lower numbers. On the other 20 questions, the old code got 5 right, the new code 12 with Turkcell-LLM-7b and 15 with qwen3.5:4b.

`backend/evaluation/arama_olcumu.py` measures only the search. The right passage is in the first 5 results for 30 of its 40 questions.

## Limits

The model can still give wrong answers, even when it finds the right document. In the tests it mixed up rows of the tuition fee table, for example. The university data was collected in 2025-2026 and is not updated automatically on your machine, so check dates and rules on [selcuk.edu.tr](https://www.selcuk.edu.tr).

## License

MIT, see [LICENSE](LICENSE). Contributors are listed in [CONTRIBUTORS.md](CONTRIBUTORS.md).
