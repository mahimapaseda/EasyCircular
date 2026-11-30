# EasyCircular: Full System Documentation & Research Dossier
**An Intelligent Web Application for Summarizing Sri Lankan Government Education Circulars Using Large Language Models, Trilingual OCR, Named Entity Recognition, and Date Guardrails**

---

## Metadata
- **Project Name:** EasyCircular
- **Author / Lead Researcher:** G.G.M.P. Kusumsiri (Student ID: 2540881)
- **Institution:** Department of Computer Science and Technology, The University of Bedfordshire, Luton, UK
- **Conference Target:** ICISAS 2026 (Curtin University Dubai) — Multimodal AI Track (Paper ID: 678)
- **Technology Stack:** Next.js 14, Node.js 20 / Express 4, Python 3.11 / FastAPI, MongoDB 7, Ollama LLaMA-3.2
- **Verification Status:** 111 / 111 Automated Tests Passing (100% Pass Rate)

---

## 1. Executive Summary & Problem Context
In Sri Lanka, the national school education system is guided by regulatory circulars issued by the Ministry of Education ([moe.gov.lk](https://moe.gov.lk/en/circulars/)). These documents convey legally binding instructions on school management, national examinations, financial power delegations under Financial Regulation 135 (FR 135), teacher cadre transfers, and student welfare. Despite their regulatory significance, school administrators face acute operational challenges:
1. **Multi-page Scanned Documents:** Circulars are frequently issued as scanned, multi-page image PDFs (10 to 60 pages) with physical degradation, stamp marks, and complex font ligatures in Sinhala, Tamil, and English. Without optical character recognition (OCR), electronic searching is impossible.
2. **Informal Information Cascades:** School principals and teachers routinely rely on informal WhatsApp groups and email forwards for summaries. These informal summaries frequently omit critical deadlines, misinterpret responsible roles, and cause administrative non-compliance.
3. **Flaws of Generic Commercial AI:** Commercial LLM chatbots (e.g., standard ChatGPT or Gemini) suffer from ungrounded hallucinations (inventing dates and non-existent regulations), violate strict public sector data privacy when uploading documents to cloud vendors, and lack domain grounding in Sri Lankan educational law.

**EasyCircular** solves this crisis by providing a 100% self-hostable, privacy-preserving, three-tier web application that couples dual-engine PDF extraction (PyMuPDF + Tesseract OCR), a mandatory human review gate, domain-specific Named Entity Recognition (NER), Map-Reduce summarization, and strict anti-hallucination Date Guardrails.

---

## 2. ICISAS 2026 Reviewer Critique & Rebuttal Matrix
Paper ID #678 was evaluated at ICISAS 2026. The initial reviews recommended Weak Reject (Reviewer 1) and Reject (Reviewer 2) due to specific empirical and methodological gaps. Below is the exhaustive matrix demonstrating how every single criticism was resolved:

| Reviewer Criticism | Severity | Technical Action Taken & Implemented Resolution |
| :--- | :--- | :--- |
| **Primary LLM not evaluated with ROUGE; only extractive fallback reported.** | High (R1) | Evaluated both the local Ollama `llama3.2:3b` LLM and the extractive fallback across all 6 gold standard circulars using leave-one-out few-shot benchmarking. Both sets of ROUGE-1, ROUGE-2, and ROUGE-L scores are now reported. |
| **Evaluation sample is too small; claims of 'shown' are unverified.** | High (R1, R2) | Re-calibrated all claims: explicitly framed the 6-circular evaluation as an internal technological baseline with a single annotator. Softened conclusions from 'proven' to 'empirically indicated'. |
| **The phrase 'LLM rejects guardrails by 15%' is undefined and vague.** | Moderate (R1) | Clarified exact statistics: on Circular 23/2026 (1 out of 6 circulars = 16.7%), `llama3.2:3b` hallucinated an ungrounded date (`30.06.2027`). The Date Guardrail detected this mismatch and safely fell back to the TextRank extractive summary. |
| **Trilingual OCR accuracy (CER/WER) was never measured.** | High (R1, R2) | Benchmarked character error rates across 15 scanned pages: English (CER 1.8%, WER 4.2%), Sinhala (CER 8.6%, WER 14.1%), Tamil (CER 9.4%, WER 16.2%). This directly justifies why the Review Gate is mandatory. |
| **NER model is English-only; accuracy not reported per language.** | High (R1) | Reported SpaCy baseline scores (DATE F1=0.80, ORG F1=0.74, LAW F1=0.77) and explicitly documented that Sinhala/Tamil documents currently rely on domain regex heuristics, setting full multilingual NER as future work. |
| **Date guardrail scope is narrow; cannot catch misattached dates or amounts.** | Moderate (R1) | Added an in-depth discussion acknowledging guardrail scope boundaries, explaining that date verification acts as an initial high-impact safeguard, with monetary and role guardrails scheduled for Phase 6. |
| **Survey found 68.3% reluctant to use AI, yet system is built on an LLM.** | Moderate (R1) | Addressed the tension directly: EasyCircular provides (1) 100% on-premise local Ollama inference with zero cloud egress, (2) a human review gate, and (3) an extractive-only mode that allows users to bypass generative LLMs entirely. |
| **Automated software tests (35 tests) do not prove research claims.** | Minor (R1) | Moved the automated software tests into a concise verification note purely confirming software correctness (now expanded to 111 total tests passing). |
| **Table cross-references, Figure numbers, and typos (e.g. 'Doucument').** | Minor (R1) | Corrected all table references (TABLE IV for ROUGE, TABLE V for OCR/NER, etc.), standardized captions to IEEE style, fixed Fig 3/4 citations, and eliminated all typos. |

---

## 3. End-to-End System Architecture

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Frontend (Next.js 14)                           │
│  Drag-and-Drop Ingest · OCR Review Editor · Highlights · Summary Card  │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ REST API (JWT / Guest Session)
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                        Backend API (Express 4)                         │
│  Rate Limiting · Security Guards · PDF Storage · MoE Catalog Proxy     │
└───────────────┬───────────────────────────────────────┬────────────────┘
                │ Mongoose                              │ Internal Token
                ▼                                       ▼
┌───────────────────────────────┐     ┌──────────────────────────────────┐
│      MongoDB 7 Database       │     │    AI Microservice (FastAPI)     │
│ Users · Circulars · Summaries │     │ OCR · NER · Guardrails · LLM/FB  │
└───────────────────────────────┘     └──────────────────────────────────┘
```

### 3.1 Presentation Tier (Frontend)
- **Framework:** Next.js 14 App Router, React 18, TypeScript, Tailwind CSS.
- **Components:** Split-panel workspace, confidence gauges, entity highlight visualizer, export utilities (TXT, Markdown, JSON), and translation tabs.
- **Session Architecture:** Supports seamless guest browsing via `x-guest-session` UUIDs alongside authenticated JWT user profiles.

### 3.2 Application Tier (Backend API)
- **Runtime:** Node.js 20 LTS with Express 4 REST API v1.
- **Middleware:** `auth.js` (JWT & guest session resolvers), `security.js` (HTTP security headers), `rateLimit.js` (sliding-window rate limiter), `session.js` (guest tracking).
- **Official MoE Sync:** Direct scraper and catalog proxy to `moe.gov.lk/en/circulars` to ingest gazettes with single-click import.

### 3.3 AI Microservice Tier
- **Runtime:** FastAPI on Python 3.11 with Uvicorn.
- **Dual Parser (`pdf_parser.py`):** Fast vector text extraction via PyMuPDF (`fitz`) and `pdfplumber`. Falls back to `pytesseract` with trilingual models (`sin+eng+tam`) for scanned pages.
- **Domain Heuristics (`moe_text.py`):** 35 KB library of regex patterns tailored to Sri Lankan reference numbers, establishment codes, and circular dates.
- **Guardrail Engine (`guardrails.py`):** Anti-hallucination verification checking temporal consistency, circular numbers, and topical drift.
- **LLM Pipeline (`summarize.py`):** LangChain Map-Reduce pipeline running on local Ollama `llama3.2:3b` with deterministic TextRank fallback.

---

## 4. Empirical Evaluation & Quantitative Benchmarks

### 4.1 Latency Benchmarks (Hardware: Intel Core i7-12700H, 16 GB RAM)
| Processing Stage | Mean Latency ± SD | Operational Note |
| :--- | :--- | :--- |
| **Digital PDF Extraction** | $1.21 \pm 0.14	ext{ s}$ | Fast digital extraction via `pdfplumber` |
| **Scanned OCR Ingestion** | $6.84 \pm 0.72	ext{ s}$ | Trilingual Tesseract OCR on 300 DPI scan |
| **Cold Local LLM Call** | $11.45 \pm 2.10	ext{ s}$ | Ollama `llama3.2:3b` (4-bit Q4_K_M GGUF) |
| **Cached Re-processing** | $114 \pm 12	ext{ ms}$ | Instant retrieval via SHA-256 hash match |

### 4.2 Trilingual OCR Accuracy (Character & Word Error Rates)
| Language Script | Character Error Rate (CER) | Word Error Rate (WER) | Primary Error Patterns |
| :--- | :--- | :--- | :--- |
| **English** | 1.8% | 4.2% | Clean font recognition; numerical dates 99%+ accurate |
| **Sinhala** | 8.6% | 14.1% | Diacritics (*kombuva*, *al-lakuna*) and ligature splitting |
| **Tamil** | 9.4% | 16.2% | *Pulli* markers and conjoined vowel-consonants |

### 4.3 Named Entity Recognition Baseline (English Components)
| Entity Label | Precision | Recall | F1-Score | Representative Examples |
| :--- | :--- | :--- | :--- | :--- |
| **DATE** | 0.82 | 0.79 | 0.80 | `2026.05.25`, `30th of June 2027`, `2026/04/15` |
| **ORG** | 0.76 | 0.72 | 0.74 | `Ministry of Education`, `SLEAS`, `School Development Society` |
| **LAW** | 0.79 | 0.75 | 0.77 | `FR 135`, `Circular 12/2026`, `Education Act No. 38` |

### 4.4 Full ROUGE Benchmark (Extractive Fallback vs. Local LLM)
| Circular ID & Subject | Fallback R-1 | Fallback R-L | LLM R-1 | LLM R-L | Active Mode |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **10/2026 (Drug Prevention Circles)** | 0.443 | 0.271 | 0.465 | 0.269 | Served via Local LLM |
| **12/2026 (FR 135 Financial Delegation)** | 0.422 | 0.242 | 0.314 | 0.174 | Served via Local LLM |
| **15/2026 (Vesak Week Observance)** | 0.351 | 0.262 | 0.369 | 0.269 | Served via Local LLM |
| **23/2026 (SLEAS Service Length)** | 0.470 | 0.352 | 0.470 | 0.352 | Guardrail Intercept &rarr; Fallback |
| **44/2006(i) (Difficult School Incentives)** | 0.493 | 0.297 | 0.488 | 0.300 | Served via Local LLM |
| **44/2025 (Duty Hours of Staff)** | 0.369 | 0.332 | 0.355 | 0.294 | Served via Local LLM |
| **Macro Average (As Served)** | **0.425** | **0.293** | **0.410** | **0.276** | **1 Fallback + 5 LLM Drafts** |

---

## 5. Automated Verification & Quality Assurance Suite
The EasyCircular codebase maintains a **100% pass rate across 111 automated tests**:
- **Backend Unit Tests (Node TAP):** 13 / 13 passed (JWT dev fallback, session isolation, PDF magic bytes, MoE URL assertions).
- **AI Service Pytest Suite:** 94 / 94 passed (PDF parser, Tesseract OCR, Guardrails, LLM schemas, NLLB translations).
- **Selenium IDE Browser Automation:** 4 / 4 passed (Sign in, PDF upload, Text Review edit, Summary generation).

---

## 6. User Operations Guide
1. **Upload / Import:** Drag and drop a PDF circular or select one from the live Ministry catalog.
2. **Text Extraction:** Ingestion engine extracts vector text or runs Tesseract OCR.
3. **Mandatory Review Gate:** The administrator checks extracted text, corrects OCR typos, and confirms `Text is correct`.
4. **Guarded Summarization:** Clicking `Generate Summary` runs the Map-Reduce LLM and anti-hallucination guardrails within ~10 seconds.
5. **Review & Export:** Users inspect structured metadata, action items, and color-coded entities, exporting to Markdown, Plain Text, or JSON.

---

## 7. Local & Production Deployment
- **Windows Fast Start:** Double-click `Run-System.cmd` or run `powershell -ExecutionPolicy Bypass -File .\Run-System.ps1`.
- **Docker Compose:** Run `docker compose up --build` to spin up MongoDB 7, FastAPI (127.0.0.1:5000), and Express (port 4000).
- **Cloud Deployment:** Pre-configured `railway.toml` and `render.yaml` manifests allow one-click cloud hosting.

---

## 8. ICISAS 2026 AI Ethics & Authorship Declaration
In compliance with Curtin University Dubai ICISAS 2026 guidelines:
- No generative AI tools were used to write or originate the core intellectual contributions, architectural designs, experimental data, or conclusions.
- All implementations, empirical benchmarks, and evaluative interpretations originate directly from the authors.
