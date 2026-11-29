# ABC Bank Treasury Dealing Call Review

You work in ABC Bank’s treasury middle office, where recorded FX dealing calls are randomly sampled to check booking accuracy and compliance. The Head of Treasury has asked you to develop an AI-assisted workflow to prioritise calls for review and assess whether it should replace or complement random sampling.

You will receive **10 call recordings**, a trade ticket extract and a dealing policy. Use each recording’s **Call ID** to find its related tickets.

## Part 1 — Build the workflow

- Use AI speech recognition to transcribe all 10 calls with timestamps.
- Before running the LLM, prepare a **Review Priority Matrix** to define issue types, assign priorities and explain your reasons. State when unclear evidence requires **Further Review**. Save the matrix before processing the calls.
- Write a **reusable script** that uses an LLM to compare each call’s final agreed terms with the tickets and policy. Apply your matrix to select calls for priority review. Record findings, priorities, reasons and supporting timestamps, where available.
- Independently select **four distinct calls at random**.

## Part 2 — Review and recommend

- Independently review **all 10 calls** using the recordings, tickets and policy, and evaluate the AI’s findings. Record your conclusions and supporting evidence separately from the original AI results.
- Compare how many calls each method selected and what proportion of each sample contained issues confirmed by your review.
- Where your review identifies an issue or uncertainty that the AI did not flag, investigate the likely cause—such as transcription error, incorrect interpretation or application of the review matrix—and recommend how the workflow could address it.
- Write **two short paragraphs**. First, discuss the strengths and limitations of the current random-sampling process and the AI results. Then recommend how ABC Bank should review **both AI-flagged and unflagged calls**, explaining the roles of AI and human reviewers using evidence from your review.

## Deliverables

- **Three CSV files**, linked by **Call ID**:
  - **Call Transcripts** — all 10 timestamped transcripts.
  - **AI Assessments** — findings, priorities, reasons, available timestamps and selection decisions for all 10 calls.
  - **Random Sample** — four selected Call IDs, draw order and selection method.
- **One Word or PDF report** containing your Review Priority Matrix, review table for all 10 calls, sample comparison and investigation of any issues or uncertainties the AI missed. Finish with the two-paragraph discussion and recommendation.
- The **reusable script, LLM prompt, AI tools used and brief execution instructions** for another day’s files.
