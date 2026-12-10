# Local Rule-Based Chatbot

A small Flask demo for learning text matching and building a chat UI. The first matching rule handles the message. Some rules choose different phrases from built-in lists, so the same question can get different wording. The app runs locally and does not use a language model, an external AI service, or an API key.

## Run it

From the repository root:

```sh
cd Chatbot
python -m venv .venv
```

Activate the environment with `source .venv/bin/activate` on macOS or Linux, or `.venv\Scripts\Activate.ps1` in PowerShell. Then run:

```sh
python -m pip install -r requirements.txt
python -m flask --app app run --host 127.0.0.1 --port 5000
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) and try **Hello**, **Tell me a joke**, or **What is 3 + 4?**. Use a different port if 5000 is busy. This development server is for local use. `python app.py` also listens only on your computer, with debug mode off.

## How it works

- `app.py` contains the ordered rules and the Flask routes.
- `templates/index.html` sends messages and displays replies as text.
- `POST /chat` accepts JSON such as `{"message": "What is 3 + 4?"}`. A valid message returns `{"reply": "..."}`; a missing or blank message returns HTTP 400 with `{"error": "Please enter a message."}`.

## Run the offline tests

From `Chatbot/` with the environment active:

```sh
python -m unittest -v test_chat
node --test test_chat_ui.cjs
```

The Node checks use a mock page and fake fetch. GitHub Actions also runs a real Chrome check against the demo on loopback.
