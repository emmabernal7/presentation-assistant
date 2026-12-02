---
name: notebooklm
description: >-
  Rules and workflow for using the NotebookLM MCP server to query course
  notebooks, ground lectures and slides in verified academic sources, and manage
  bibliographies before drafting study guides or presentations.
---

# NotebookLM Research Workflow

Use the `notebooklm` MCP server to anchor lectures, study guides, and presentations in verified course textbooks, papers, and notes.

## Recommended Sequence
1. **List notebooks:** call `notebook_list` to find the relevant course or seminar notebook.
2. **Inspect sources:** call `notebook_get` or `notebook_summarize` to verify which textbooks, chapters, or papers are loaded.
3. **Query with citations:** call `notebook_query` with focused academic questions before drafting sections, definitions, worked examples, or exam items.
4. **Verify facts:** cross-check formulas, constants, and bibliographic references returned by NotebookLM before writing `.qmd`, `.md`, or `.pptx` files.
5. **Optional studio assets:** generate study guides, flashcards, quizzes, or audio overviews only when explicitly requested by the user.
