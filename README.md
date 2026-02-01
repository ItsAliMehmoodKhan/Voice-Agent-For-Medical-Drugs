# Voice-Agents

A lightweight voice-agent gateway for Twilio + Deepgram, with a small UI served separately under `web/`.

Quick start

1. Create a virtual environment (recommended):

   python -m venv .venv
   .\.venv\Scripts\activate

2. Install Python dependencies:

   python -m pip install -r requirements.txt

3. Start the backend server:

   python main.py

4. Start the frontend (in a separate terminal):

   cd web
   npm install
   npm run dev

The frontend connects to `ws://localhost:5000/ui` for live events.
