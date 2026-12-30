# Setup

## GitHub Codespaces
1. **Code > Codespaces > Create codespace on main**, and wait for it to finish.
2. In the terminal run `sh start.sh`, then open port **5173** from the **Ports** tab.
3. Stop the codespace when you finish, because free hours are limited.

## On your computer
You need Python 3.12 and Node 20 or newer. Run `sh start.sh`, then open http://localhost:5173.
Tests: `cd backend && pytest`.

## The read-only demo
`sh demo.sh`, then open port 8080. This is what `Dockerfile` and `render.yaml` publish.

## Optional: text written by a language model
Create a free key at console.groq.com and save it as a Codespaces secret called `GROQ_API_KEY`. Never put a key in a file. Files you upload are private by default and are never sent to the model.
