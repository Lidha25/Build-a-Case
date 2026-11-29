# ABC Bank working solution

This is the self-contained code folder to submit with the three result CSVs and your report. It contains no old runs or instructor answer key.

## What is included

| File | Purpose |
| --- | --- |
| `run_daily.py` | Runs the complete workflow with one command, including the four-call random draw. |
| `transcribe_calls.py` | Uses faster-whisper `small.en` to transcribe WAV recordings with timestamps. |
| `review_calls.py` | Uses Gemini to check transcripts against tickets, policy and the saved matrix. |
| `ASSESSMENT_PROMPT.txt` | The final prompt used for the actual matrix-based run. |
| `REVIEW_PRIORITY_MATRIX.csv` | Saved issue definitions, priorities and reasons. |
| `requirements.txt` | Software to install once. |
| `student_inputs/` | The ten example recordings, complete ticket extract and policy. |

AI tools: faster-whisper for speech recognition and `gemini-3.5-flash-lite` through the Google GenAI API for assessment. Python connects the steps and samples four distinct calls. No daily model training is needed.

## 1. Install once

Use Python 3.11 or 3.12. Open PowerShell in this folder and run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Internet is needed to install packages, download the speech model on first use and call Gemini. Speech recognition runs on your computer's CPU. Gemini requires your own API access and may incur charges. TLS verification remains enabled using the computer's trusted certificate store.

## 2. Enter your Gemini key for this PowerShell session

```powershell
$abcKey = Read-Host "Gemini API key" -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $abcKey).Password
```

Do not include your key in the submitted files.

## 3. Run the supplied case

```powershell
.\.venv\Scripts\python.exe run_daily.py
```

The program creates a fresh folder under `results/` with:

- **Call_Transcripts.csv**
- **AI_Assessments.csv**
- **Random_Sample.csv**

The `evidence/` subfolder preserves the input recordings, tickets, policy, matrix, prompt and actual Gemini requests/responses. `RUN_STATUS.json` says whether the workflow completed. Do not treat a failed run as complete. No report or independent review is generated automatically.

## 4. Run another day's files

Create a folder such as `days/2026-11-30/student_inputs/`. Put in:

- New WAV recordings, named by Call ID, for example `CALL-01.wav`.
- That day's **TRADE_TICKETS.csv**, retaining the example's column headers.
- The applicable **DEALING_POLICY.md**.

Keep the complete ticket extract, including duplicates if present. Missing tickets remain valid evidence; do not invent one for every recording. At least four recordings are needed for the random sample. Confirm and save your matrix and prompt before running.

```powershell
.\.venv\Scripts\python.exe run_daily.py --day-dir "days/2026-11-30"
```

Reuse the same installed environment and API-key session. Each run makes a new results folder. Do not reuse a previous day's transcripts. The default English speech model and Gemini model match the case; a different available Gemini model can be supplied with `--model MODEL_NAME` and must be recorded in the report.

## Check the files without calling AI

```powershell
.\.venv\Scripts\python.exe run_daily.py --check-inputs-only
```

This checks input files and ticket headers; it does not test API access or guarantee model accuracy. For a reproducible random draw, add `--random-seed 9774b51dc52517fc` to the run command. Otherwise a fresh seed is generated and saved.

## Review before submission

Keep the original AI results unchanged. Independently review all ten calls and record conclusions separately in the report. Investigate any missed issues or uncertainty and recommend how to review flagged and unflagged calls. The scripts do not incorporate the instructor's proposed fixes or claim improved accuracy. New speech or Gemini runs can produce different results from the saved case run.

Submit this **Working_Solution** folder, your **three CSV results** and your **Word/PDF report**. Your broader case submission may separately include the assignment, source materials and case explanation required by the lecturer. The old execution archives and instructor answer key are not needed to run this folder.
