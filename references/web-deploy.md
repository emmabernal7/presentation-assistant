# Course Web Publishing Workflow (MkDocs Material + GitHub Pages)

Describes how to maintain and publish a course website using **MkDocs Material** and GitHub Actions.

## 1. Site Structure
- Main configuration: `mkdocs.yml` (starter template in `templates/mkdocs.yml`).
- Published Markdown & assets: `docs/` (`docs/index.md`, `docs/guides/`, `docs/slides/`, `docs/molecules/`, `docs/javascripts/mathjax.js`).
- Large copyrighted textbooks (`docs/books/`) must be excluded in both `mkdocs.yml` (`exclude_docs`) and `.gitignore`.

## 2. Updating Navigation
Whenever you add a new study guide or slide deck:
1. Place the Markdown page in `docs/guides/` or link the deck in `docs/slides/`.
2. Register the entry under `nav:` in `mkdocs.yml`.

## 3. Mandatory Local Validation
Before running `git push`, always validate with:
```powershell
mkdocs build --strict
```
Fix any broken links, missing images, or syntax errors before deploying. For live local preview:
```powershell
mkdocs serve
```

## 4. Automated GitHub Pages Deployment
1. Copy `templates/deploy.yml` to `.github/workflows/deploy.yml` in your course repository.
2. In GitHub → *Settings → Pages*, set **GitHub Actions** as the publishing source.
3. Every push to `main` builds with `mkdocs build --strict` and deploys automatically.
