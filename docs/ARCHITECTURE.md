# How it fits together, in plain words

![Plain architecture](../frontend/public/media/architecture-plain.gif)

HD video: [../frontend/public/media/architecture-plain.mp4](../frontend/public/media/architecture-plain.mp4) (1920×1080). It also plays in the app under *See it in motion → Architecture (plain, Microsoft)*.

## The pieces

| Piece | What it does | Built with |
|---|---|---|
| **Sign in with Microsoft** | Staff use their normal WaterAid login. Their Entra ID group decides whether they review or approve. | Microsoft Entra ID (single sign-on) |
| **Shared folder** | Where the day's exports are saved: donor system, Stripe / CanadaHelps / PAD, bank, ledger. | SharePoint / OneDrive |
| **Power Automate** | Each morning, picks up new files from the folder and hands them to the assistant. | Power Automate flow (no code) |
| **Daily timer** | Starts the check at 06:00, or whenever someone presses *Run now*. Teams can add their own schedules. | Built into the assistant |
| **Matching engine** | Links each gift to its payment, its bank deposit and its ledger entry, and writes down why. | The assistant (Python) |
| **Rule book** | The plain-language rules the engine follows: sign-off value, settlement days, fees, tolerances. Every version is kept. | The assistant |
| **Database** | Every original row (never changed), every item, every decision. | SQLite for a pilot, Azure SQL to grow |
| **AI helper (pick one)** | Only for the few items the rules can't settle; it suggests, a person decides. | Claude, a model in WaterAid's Azure, an **open-source Llama running locally (Ollama)**, or the built-in offline helper |
| **Web app** | What the team sees: Today, the review queue, the trace of each item, the visual report. | The assistant (React) |
| **Teams message** | "81 items need a look" after each run. | Power Automate / Teams webhook |
| **Decision log** | Who decided what, when and why. Tamper-evident (each entry is chained to the previous one). | The assistant |
| **Learning** | Repeated "teach" decisions become a proposed rule change. A manager approves it, creating a new rule-book version. | The assistant |
| **Excel & PDF report** | The visual report and the evidence pack, saved to the month-end folder. | The assistant → SharePoint |

## Where it runs
- **Pilot:** one command (`./run.sh`) on a laptop or a small server inside WaterAid.
- **Production:** Azure App Service behind Entra ID sign-in, with the database on Azure SQL and files on SharePoint.
- **Data stays where WaterAid chooses.** No connection to live payment or banking systems, no card data. With the offline or local-Llama helper, nothing leaves WaterAid's environment.

## Swapping pieces
- **New data source:** add its export to the shared folder. If its column names are new, add them to the header list.
- **Different AI helper:** pick it on *Files & runs → AI assist provider*. Nothing else changes.
- **Different notifications** (email instead of Teams): change the Power Automate step.
- **Different hosting:** the same app runs on Azure, AWS ([ARCHITECTURE_AWS.md](ARCHITECTURE_AWS.md)) or on-premises.
