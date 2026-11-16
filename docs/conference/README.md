# EasyCircular IEEE Conference Paper

Three builds are supported:

| Build | Template | Content | Body language |
|-------|----------|---------|---------------|
| **A4 revised (recommended for resubmission)** | `conference-template-a4.docx` | `content-revised-si.yaml` | English headings + Sinhala body |
| Letter | `conference-template-letter.docx` | `content-letter-en.yaml` | English headings + Sinhala body |
| A4 (legacy) | `conference-template-a4.docx` | `content.yaml` | English headings + Sinhala body |

The revised A4 build answers ICAC2026 reviews: fallback and leave-one-out llama3.2:3b ROUGE, counted guardrail fallbacks, aligned Fig. 1–5 / TABLE I–V, and honest evaluation limits.

## Output

| File | Description |
|------|-------------|
| `EasyCircular-Conference-Paper-Revised.docx` | A4 ICAC-revised paper (Sinhala body) |
| `EasyCircular-Conference-Paper-Revised-Blind.docx` | Double-blind A4 revised copy |
| `EasyCircular-Conference-Paper-Revised.pdf` | Optional PDF (Windows + Word) |
| `EasyCircular-Conference-Paper-Letter.docx` | US Letter revised paper (Sinhala body) |
| `EasyCircular-Conference-Paper.docx` | Legacy A4 Sinhala-body paper |
| `content-revised-si.yaml` | Revised A4 source (EN abstract + SI body) |
| `content-letter-en.yaml` | Letter source (EN abstract + SI body) |
| `content.yaml` | Legacy A4 source |

## Structure

| Section | Notes |
|---------|-------|
| I. INTRODUCTION | Background → problem → contributions → RQs |
| II. RELATED WORK | Transformers, summarization, NER, OCR, gap |
| III. PROPOSED SYSTEM | Survey, architecture, workflow, guardrail limits |
| IV. RESULTS AND DISCUSSION | Latency, fallback ROUGE, tests (correctness only) |
| V. CONCLUSION | Honest RQ framing + future eval work |

## Figures and tables

| Item | Section |
|------|---------|
| Fig. 1 Survey key findings | III |
| Fig. 2 Architecture | III |
| Fig. 3 Algorithm flowchart | III |
| Fig. 4 Summary UI | IV |
| Fig. 5 ROUGE-L fallback vs LLM | IV |
| TABLE I Survey findings | III |
| TABLE II Technology stack | III |
| TABLE III Latency | IV |
| TABLE IV ROUGE by circular (fallback vs LLM) | IV |
| TABLE V Automated tests | IV |

## Generate

```powershell
# A4 ICAC-revised paper, Sinhala body
npm run generate:conference-paper:revised
python scripts/generate_conference_paper.py --revised --blind --no-pdf

# US Letter revised paper
npm run generate:conference-paper:letter

# Legacy A4 paper
npm run generate:conference-paper
```

## Checklist

- [ ] Replace `[email placeholder]` on author lines
- [ ] Confirm A4 page size (8.27 × 11.69 in) for the revised build
- [ ] Confirm Fig. 1–5 and TABLE I–V appear once each
- [ ] Confirm abstract reports fallback and LLM ROUGE macros and 1/6 guardrail fallback
- [ ] No leftover IEEE template boilerplate
