# SimpleCTI V2 · Reproducibility of the 40-case experiment

This experiment examined how to adapt a cyber threat intelligence (CTI) message for four audiences while preserving the meaning and factual content of the source. The same **40 cases** were evaluated for each of four audience profiles (strategic, operational, tactical, and technical), for a total of **160 messages**.

| Directory | Contents |
|---|---|
| [01_Entradas](01_Entradas/) | [40 source messages](01_Entradas/Mensagens_originais.csv), bilingual glossary, vector index, and lexical keys |
| [02_Metodo](02_Metodo/) | [Parameters](02_Metodo/Parametros.json), [research code](02_Metodo/simplecti/), and [evaluation instruments](02_Metodo/Avaliacao/) |
| [03_Resultados](03_Resultados/) | [Evaluated messages](03_Resultados/Mensagens.csv), [retrieved concepts](03_Resultados/Conceitos.csv), [responses by evaluator](03_Resultados/Avaliacoes.csv), and [individual case records](03_Resultados/Registros_por_caso/) |

Each case has an identifier from C01 to C40 that links the source CVE to its results. The CSV files use UTF-8 encoding and commas as delimiters. C26 and C38 have distinct CVE identifiers but identical descriptions. The study retained both as separate units of analysis.

## Methods

**Retrieval.** Both input and output messages were in English. Preprocessing identified text spans, expressions, and candidate concepts. For each query, the system retrieved the five nearest neighbors from an index of 2,030 vectors with 768 dimensions each. An auxiliary lookup used 24 lexical keys. The bilingual glossary contains 1,015 concepts. The system checked each candidate in context to determine which concepts to pass to each audience profile, together with their definitions, explanations, and audience-specific guidance.

**Message generation.** All four profiles shared the same preprocessing of each source message. For each profile, the system assessed the original and, when at least one concept was confirmed, generated an alternative and revised it at most once. The strategic profile used R5.8, first for C09, C16, C26, C29, and C31 and then for the remaining 35 cases. The operational, tactical, and technical profiles retained their R4 results.

**Selection.** The internal rubric assigned 0 to 4 points per item. For each category, the percentage score was 100 times the sum of the points awarded divided by the maximum possible score for the applicable items. To qualify for selection, a message had to preserve all critical elements, have no unresolved uncertainty, and score at least 70% in each applicable category (conceptual sufficiency, glossary application, and quality). When both messages qualified, the system considered their scores and the evaluator’s preference for the message better suited to the intended audience. R4 presented the pair in one order. R5.8 presented it in both orders, reversing the positions of the messages for the second comparison.

## Code and experimental settings

The code includes the retrieval routines and the processing routines for each audience profile. The integration code in [experimento.py](02_Metodo/simplecti/experimento.py) was reorganized to separate the experimental procedures from the infrastructure used in the original runs. The preprocessing function takes a case identifier, the source message, and an inference session. The generation function takes the shared preprocessing output, the audience profile, and the inference session. The internal profile names are `strategic`, `operational`, `tactical`, and `technical`.

The original runs used Python, NumPy, `jsonschema`, `requests`, Ollama 0.40.21, `embeddinggemma:300m`, and `qwen3.8:27b`. The generation model used a temperature of 0, a random seed of 42, a context window of 32,768 tokens, and a maximum output length of 8,192 tokens. The parameter file records the full model identifiers. The package does not include model weights. Researchers may choose their own computing environment. New inference runs may yield different outputs.

## Evaluation and interpretation

Claude and Gemini each received ten evaluation forms with four cases per form. The original message served as the reference. The five dimensions were preservation of meaning (`P`), information fidelity (`F`), interpretability (`I`), communicative sufficiency (`S`), and suitability for the audience’s level of understanding (`A`).

The data retain the original response codes `C` (agree), `N` (neither agree nor disagree), and `D` (disagree). For a given audience profile, evaluator, and dimension, the favorable response rate is the number of `C` responses divided by the total number of responses in the selected subset.

The messages table contains **all 160 evaluated messages**. The `grupo` column distinguishes the **156 messages in the main analysis** from the **four controls**. In the strategic profile, R5.8 left C07, C12, C34, and C40 under review. The evaluators received the R5.5 versions of these four messages as controls. The main analysis therefore includes **36 strategic cases from R5.8** and **40 cases from R4 for each of the other three profiles**.

For C19, the strategic selection was reconstructed from 12 stored responses after exact duplicates were removed from four evidence lists. For C30, no concepts were confirmed, so the selection rule retained the original message. The raw processing record still lists the case as pending, while the final table records the decision to retain the original under this rule.

The [strategic comparison](03_Resultados/Comparacao_estrategica.csv) assessed the two statements from the article separately. Q1 measures whether the simplified message is easier to understand than the original. Q2 measures whether it preserves the original meaning. Messages identical to the source received `N` for Q1. Direct preference was recorded separately. The [human ratings](03_Resultados/Referencia_artigo.csv) apply only to the GPT-4o outputs evaluated in the article. The available records do not specify the exact versions of Claude and Gemini.

## Corpus and baseline reference

Vehomäki, V., & Kaski, K. (2026). *Automatic Simplification of Common Vulnerabilities and Exposures Descriptions*. Nordic Machine Intelligence, 6(4), 8–19. [Article](https://doi.org/10.5617/nmi.13414) · [Authors’ data](https://version.aalto.fi/gitlab/vehomav1/simplification_nmi).

The reference copy identifies revision `a409e8db033e7aa493b0cbd23509afd65cf6b0d8`. The GPT-4o messages come from the `simplification` column in the authors’ `outputs/test_set_gpt-4o_simplifications.csv` file. Each message was matched to its source by CVE identifier. The human response counts come from `survey_data/Survey round 1 response counts.csv` and `survey_data/statement_per_cve_agreement_survey_1.csv`.
