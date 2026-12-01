---
title: Homemade RAG
emoji: 📚
colorFrom: blue
colorTo: green
sdk: gradio
sdk_version: 6.32.0
python_version: "3.12"
app_file: app.py
pinned: false
short_description: Ask an open exercise-science textbook, with cited sources
models:
  - BAAI/bge-m3
# bge-m3 is downloaded when the Space is built, not each time it wakes (ADR 0014): the files
# sentence-transformers reads, plus the safetensors weights transformers takes from the
# model's conversion pull request.
preload_from_hub:
  - BAAI/bge-m3 config.json,config_sentence_transformers.json,modules.json,sentence_bert_config.json,1_Pooling/config.json,pytorch_model.bin,sentencepiece.bpe.model,special_tokens_map.json,tokenizer.json,tokenizer_config.json
  - BAAI/bge-m3 model.safetensors 9a0624b896d81da7492a910ffa53731274b6cf3d
---

# Homemade RAG: public demo

A homemade, NotebookLM-style assistant: ask a question about a document and get an answer that cites the sections it comes from. Each citation opens the passage the model read.

The code, the method and the evaluation are on GitHub: [Gabri92/Homemade_RAG](https://github.com/Gabri92/Homemade_RAG).

## The document

*[Introduction to Exercise Science for Fitness Professionals](https://mhcc.pressbooks.pub/hpe172)*, by Amanda Shelton (ed.), MHCC Library Press, used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its text was extracted, split into sections and chunks, and embedded for search; images are not included. The authors and the publisher do not endorse this demo or its answers. Details: `ATTRIBUTION.md`.

## Limits

- Questions and answers are in English only.
- Answers come from the document only and are not medical advice.
- Every question is paid by the author, so the demo has a daily budget and a number of questions per visitor per day. When a limit is reached, the page says so.

## Privacy

**Who is responsible.** Gabriele Baldi runs this demo as a personal project and is the controller of the data it processes. Contact: gabriele.baldi.92@gmail.com.

**What is processed, why, and for how long.**
- *Your question*, to answer it: it is sent to the Anthropic API, which generates the answer, and is not stored by the demo (no logs, no cache). Anthropic keeps API data for up to 30 days under its own terms.
- *Your IP address*, to apply the per-visitor limits and prevent abuse (legitimate interest). It is kept only in memory, as a hash with a random key that changes every day and is never written, so visitors cannot be recognised from one day to the next.
- *Hugging Face*, which hosts the page, may record IP addresses in its own technical logs under its privacy policy.

**Please do not enter personal or health data** in your questions: the demo does not need them.

**Where the data goes.** Anthropic and Hugging Face are based in the United States. The transfer relies on the safeguards in their terms, such as the EU-U.S. Data Privacy Framework or the European Commission's Standard Contractual Clauses.

**Your rights.** You can ask for access, deletion, or object to the processing by writing to the contact above. You can also lodge a complaint with your data protection authority (in Italy, the [Garante per la protezione dei dati personali](https://www.garanteprivacy.it)).

The demo sets no tracking cookies and uses no analytics.
