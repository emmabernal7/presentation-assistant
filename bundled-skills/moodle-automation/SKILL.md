---
name: moodle-automation
description: >-
  Automates teaching workflows on any Moodle LMS instance: secure persistent
  login, uploading lecture materials (PDF, PPTX, DOCX, HTML), generating and
  importing Moodle XML or GIFT question banks, creating quizzes and
  assignments, and executing browser-assisted Moodle tasks via browser-use.
---

# Moodle Automation Skill

Use this skill whenever the user asks to interact with a Moodle LMS instance: uploading lecture materials, generating/importing exams (Moodle XML or GIFT), creating assignments, or assisting with gradebook entry.

## Core Tools
- **Local CLI (`moodle_assistant.py`):**
  - `python moodle_assistant.py login` — Opens Chromium with a persistent local profile (`moodle_profile/`) so you sign in once without storing passwords in plaintext.
  - `python moodle_assistant.py estado` — Checks configuration, browser readiness, and optional Moodle Web Services token.
  - `python moodle_assistant.py examen ...` — Generates validated Moodle XML or GIFT exam files from drafts in `./exams/`.
  - `python moodle_assistant.py subir-clase ...` — Uploads lecture files to a target course and section.
- **MCP Server (`moodle_agent/mcp_server.py`):** exposes Moodle automation tools directly to Antigravity.

## Strict Safety Rule
> **NEVER** click the final **"Save"**, **"Submit"**, or **"Publish grades"** button, and **NEVER** make an exam visible to students without first presenting a full summary of the filled fields, course, section, and attachments and receiving explicit confirmation from the user (`MOODLE_CONFIRM_BEFORE_PUBLISH=true`).

## Detailed Workflows
See [references/moodle_workflows.md](references/moodle_workflows.md) for step-by-step procedures on question bank imports, assignment creation, and gradebook safety checks.
