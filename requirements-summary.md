The ask in one sentence
Build a small, fully-local Python CLI prototype that reads the mock files in data/ and emits a structured, evidence-cited launch readiness report answering: "Is this launch ready, what are the top risks, and what should the business do next?"

Hard requirements
The report must contain exactly these fields: Launch Name, Overall Readiness Status, Executive Summary, Top Risks, Evidence/Citations, Recommended Actions, Confidence Level, and Human Review Required (Yes/No). The PDF gives a worked example on page 5 showing citations at the level of inventory.csv: SKU SL-203-BLK-2X has 42 units against 180 expected demand — so citations need to name the source file and the specific record, not just the file.

The workflow must be deterministic. This is stated explicitly and is the crux of the exercise. They want you to draw a clear line between deterministic logic (thresholds, completeness checks, scoring, escalation rules) and LLM reasoning (summarization, theme extraction from unstructured feedback). They warn against a "generic chatbot" — they want a repeatable business process translated into a controlled AI workflow.

No external systems. No Snowflake, Oracle, or ERP connections. Local CSV/XLSX/JSON/MD only. But be ready to answer live how you'd wire it up and scale it.

LLM access must not require credentials. Pick one: a local LLM client, or an LLM client abstraction that could later point at AWS Bedrock. A real provider is acceptable only if it's trivial and non-distracting.

Required deliverables
A private repo or zip with README.md, app/, data/, and evals/ or tests/ (docs/ optional). The working prototype needs a documented run command and example output. The README must cover problem framing, assumptions, how to run, architecture overview, design tradeoffs, known limitations, and a production roadmap. Code needs clean separation between data loading, analysis, orchestration, and output generation. Tests should validate that expected risks appear, evidence is included, and high-risk launches trigger human review.

What they're grading
They say twice that they care more about architecture, judgment, and engineering approach than integrations. The named evaluation dimensions are reliability, traceability, failure handling, evidence grounding, human review, and cost-aware design. Security and permissions are explicitly out of scope for the code but expected as discussion. The README should also state what you intentionally left out.

Two things worth noting
Your data/ folder has a returns_data.csv and a docs/data_dictionary.md that the PDF's file listing doesn't mention — the PDF says "such as," so treat its list as illustrative. And the PDF states plainly that no file will tell you what the risks or the workflow are; inferring the analysis structure from the raw data is part of the test. Expect the data to be incomplete or internally contradictory on purpose, since handling incomplete and conflicting information is a listed requirement.