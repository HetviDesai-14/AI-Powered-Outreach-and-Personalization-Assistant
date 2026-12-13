# ContextMail
### AI-Powered Outreach and Personalization Assistant

**Turn a public job posting into an editable, evidence-based B2B introduction. You stay in control of every claim.**

[![Python tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Runs locally](https://img.shields.io/badge/runs-100%25%20locally-brightgreen)

**Python · LangGraph · ChromaDB · Llama 3.1 · Ollama · Streamlit**

> Local, single-user prototype. It **drafts** text only. It cannot send email. See [Responsible use](#responsible-use-and-legal-notes).



## What it does

A clinic is hiring an automation engineer and mentions incomplete referrals. ContextMail:

1. Loads the job text (public URL, pasted text, or a fictional sample)
2. Finds the business needs in it
3. Searches **your** portfolio for relevant past work
4. Lets **you** choose which projects the writer may mention
5. Drafts a short email you can edit and download

The hiring notice is a clue about a problem. It does not prove the company wants to hire a vendor, and the drafts say so.

## Run it

Needs Python 3.12.

**Windows:** double-click `Start-ContextMail.bat` (creates a virtual environment, installs dependencies, opens the app).

**Or by hand:**

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt     # Windows: .\.venv\Scripts\python.exe
.venv/bin/python -m streamlit run app.py
```

Open <http://localhost:8501> if the browser does not start. Stop with `Ctrl+C`.

### Try it without downloading any model

1. Keep **Offline preview** selected. Choose **Sample → Healthcare → Load example**.
2. Click **Analyze & retrieve** and check the retrieved text.
3. Tick **Referral intake assistant**.
4. Edit sender, recipient and call to action, then click **Draft email**.
5. Edit or download the draft. Try again with nothing ticked to get a discovery question instead.

Preview mode runs the real LangGraph and ChromaDB pipeline, but with hashed word vectors and a fixed English template. It is for testing the flow, not writing quality.

### Use local AI (optional)

Install [Ollama](https://ollama.com/download), then:

```bash
ollama pull nomic-embed-text
ollama pull llama3.1:8b
```

Plan for several GB of disk space. CPU-only is slow. No API key or paid service is needed. In the app choose **Llama 3.1 + Ollama**, then enter a public HTTPS job URL, or use **Paste text** for pages behind a login or built with JavaScript.

## How it works

```mermaid
flowchart TD
    A["URL, pasted text or sample"] --> B["Review and chunk"]
    B --> C["Embed and store job in ChromaDB"]
    C --> D["Retrieve job passages"]
    D --> E["Extract company, role and needs"]
    E --> F["Search portfolio in ChromaDB"]
    F --> G{"You select evidence"}
    G -->|Selected| H["Draft with approved projects"]
    G -->|None| I["Draft a discovery question"]
    H --> J["Check, edit and export"]
    I --> J
```

- **`posting.py`** loads a page. It prefers structured `JobPosting` data and falls back to readable HTML (max 2 MB, first 24,000 characters).
- **`workflow.py`** holds two small LangGraph workflows: *analyze* (chunk, embed, retrieve, extract, match) and *write* (draft, check). Chunks are up to 900 characters with 120 overlap. Chroma returns at most two portfolio candidates by cosine distance, and a nearest neighbor can still be irrelevant.
- **`app.py`** is the Streamlit interface and the human review step between the two workflows.
- **Only the projects you tick** reach the writing prompt. The model is told to invent no outcomes, clients, links or numbers.
- **Light checks** warn about over-length drafts, percentages, "guarantee" wording and missing evidence. They cannot verify facts, so read every draft.

### Safety choices

| Risk | What the code does |
|---|---|
| Fetching private or internal addresses (SSRF) | HTTPS only; every address and redirect must be a public IP; the checked IP is pinned; TLS is verified for the real host name |
| Scraping where it is not wanted | Reads the site's **`robots.txt`** first and stops if it disallows access. A server error or network failure counts as "not allowed" |
| Huge pages | Pages over 2 MB, and robots files over 500 KB, are refused |
| Prompt injection from job text | The text is labelled untrusted data in the prompts, and the model only sees projects you selected |
| Data leaving your machine | Models run locally through Ollama. The only outside request is fetching the URL you entered |

## Use your own portfolio

All six projects and three postings that ship with the repo are **fictional**. Edit [`data/portfolio.json`](data/portfolio.json) and restart the app. Give each project a unique ID and a domain (`Healthcare`, `Manufacturing` or `Retail`), and describe only work you can back up.

```json
[
  {
    "id": "HC1",
    "domain": "Healthcare",
    "title": "Referral intake assistant",
    "summary": "Extracted referral fields and flagged incomplete forms for review using Python and OCR."
  }
]
```

> `data/portfolio.json` is tracked by Git. Do not put confidential or customer-identifying details in it if you publish your fork.

## Responsible use and legal notes

This is a drafting aid, not a mass-mailing tool, and it has no send function. **This section is general information, not legal advice.**

- **Unsolicited email is regulated.** In many places, including the EU and Germany (where unsolicited commercial email is restricted under UWG §7), contacting people you have no relationship with can be unlawful, even business to business. Check the rules for your country and audience before sending anything.
- **Personal data.** Names and email addresses are personal data under the GDPR. Job postings can contain recruiter details. Collect only what you need, identify yourself clearly in any message, and give an easy way to opt out.
- **Website terms.** Use only pages you are allowed to access. The app honors `robots.txt` but cannot read a site's terms of service. If in doubt, paste the text yourself.
- **Check every claim.** The model can make mistakes. A draft must never state experience you do not have. The app only lets the writer mention projects you selected.
- **Local storage.** Chroma keeps job text, portfolio documents and vectors under `.contextmail/`, including older versions. The folder is ignored by Git. Stop the app and delete it to reset.

## Tests

```bash
python -m unittest discover -s tests -v
```

Covers parsing, URL safety and redirects, `robots.txt` rules, document isolation, sample matching, model request format, evidence selection and the Streamlit interface. All network and model calls are mocked. GitHub Actions runs the suite on every push and pull request.

To include a live smoke test (needs Ollama and both models):

```bash
LIVE_OLLAMA=1 python -m unittest discover -s tests -v      # PowerShell: $env:LIVE_OLLAMA="1"
```

The smoke test only checks that drafts are returned. Judge relevance and accuracy yourself.

## Project layout

```
app.py              Streamlit interface and human review step
workflow.py         LangGraph analyze + write workflows, Ollama and preview engines
posting.py          Safe page fetching, robots.txt, parsing, chunking
data/               Fictional portfolio and sample job postings
tests/              Automated tests (no network, no models required)
.github/workflows/  CI
```

## Limitations

- Single user, local only, no login
- Retrieval can miss relevant text and the model can invent details
- Long or non-English postings need extra care
- Quality of retrieval and writing has not been benchmarked

## License

[MIT](LICENSE)

## References

[LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) · [Chroma](https://docs.trychroma.com/) · [Llama 3.1](https://ollama.com/library/llama3.1) · [Nomic Embed Text](https://ollama.com/library/nomic-embed-text)
