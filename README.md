<!-- jr-brand:start -->
<p align="center">
  <a href="https://jannikreinhard.com/">
    <img src="https://raw.githubusercontent.com/JayRHa/.github/main/assets/readme/brand-header.png" alt="Jannik Reinhard — I help enterprises ship secure AI agents" width="100%">
  </a>
</p>
<p align="center">
  <a href="https://jannikreinhard.com/">Website</a> ·
  <a href="https://www.linkedin.com/in/jannik-r/">LinkedIn</a> ·
  <a href="https://x.com/jannik_reinhard">X</a> ·
  <a href="https://www.youtube.com/@jannikreinhard">YouTube</a>
</p>
<!-- jr-brand:end -->

# Document Manager

**Type:** Tool or application · **Status:** Community project

## Overview

Find a receipt by a word on the page, review an invoice or see which reminders are overdue. Document Manager keeps the original files, OCR text and metadata in a self-hosted archive. You can upload, search, preview and download without an AI account.

![Library with seven sample files, review filters and a receipt preview](assets/library.png)

## Quickstart

Install Docker and Git. For a local trial with a new volume, run these commands from a terminal.

```sh
git clone https://github.com/JayRHa/document-manager.git
cd document-manager
docker build -t document-manager:local .
docker run --name document-manager -d -p 127.0.0.1:8000:8000 \
  -v document-manager-data:/app/data document-manager:local
```

1. Open [Document Manager](http://127.0.0.1:8000/) and create the first administrator while the service is only reachable on your computer.
2. Select **Add documents** and upload an example PDF or image. Allow time for Tesseract to extract the text, then refresh the library.
3. Press **/**, type a phrase from the page and press Enter. Clear the query to return to the full list. Select a row to preview its text and metadata. **Open document** shows the full record.
4. Use **To review**, **Failed**, **Overdue** and **Tax records** to narrow the results. Each count reflects the current search. The **Filters** tab has detailed date and metadata controls.

Use `docker stop document-manager` and `docker start document-manager` to pause and resume. The named volume holds the archive. Keep a separate backup.

## Existing installations

This is the maintained successor to `JayRHa/DocumentManagement`. Before upgrading, stop writes and back up your complete data directory, database, external storage and configuration. Verify a restore to an isolated instance. Test the new version on a copy first.

- Existing bcrypt passwords still work. Newly set passwords use Argon2. Sign in again if a previous session has expired.
- Local search uses the document database directly. It includes titles, file names, senders, tags, notes, summaries and OCR text. It matches words across fields and returns 24 records per page.
- Semantic search now reads a local SQLite index in `embeddings.sqlite3`. Existing Chroma files are left in place. The application no longer queries a Chroma server. Old vectors are not imported automatically.
- If you use semantic search, confirm the provider, model and costs, then choose **Settings → Revectorize All**. Check failures afterwards. Individual records are replaced only after a new embedding is available. The index scans vectors linearly and is designed for personal archives.
- To roll back, restore your backup with the previous image and configuration. Retain the old index until you have checked your results.
- If you use custom OCR binaries, set `TESSERACT_PATH` (file) and `POPPLER_PATH` (directory) on the server before upgrading. The settings page accepts these values and standard installation paths. Set `BACKUP_FOLDER` on the server for scheduled and manual tar archives. Use a private, dedicated directory without symlinks. Configuration ZIPs stay in `data/backups`.
- Previews, downloads and permission checks now require a library record inside the configured storage directory. Move linked files into storage before upgrading.

## Deployment and privacy

Set `ENVIRONMENT=production` and a persistent random `SECRET_KEY` for an HTTPS deployment. See [.env.example](.env.example). Keep credentials outside Git. Terminate TLS at a trusted proxy, restrict network access and review permissions before inviting users. Protect the volume and backups as sensitive data, including OCR text, embeddings, settings and logs.

Optional AI features can send document contents and questions to the provider you configure. Review retention, authorization and billing before enabling them. OCR, library search and the bundled [browser assets](frontend/vendor/README.md) work locally.

Use the administrator settings to verify OCR on a generated image and PDF, check the configured folders, or refresh library size. SQLite optimization runs `PRAGMA optimize` to check query statistics. Settings export, import and ZIP downloads cover non-secret preferences. Store credentials separately. Full backups can still contain secrets.

## Development

The container runs Python 3.13. Local unit tests also cover Python 3.12. Use Python 3.12 or 3.13 with Tesseract, Poppler and libmagic installed. In an isolated environment, run the following from the repository root.

```sh
python -m pip install -r requirements-dev.txt
python -m pip check
python -m pytest tests -q
```

The [CI workflow](.github/workflows/ci.yml) also builds a disposable container and runs [an end-to-end check](scripts/check_container.py) with a generated PNG and PDF. This check creates an administrator and uploads files. Run it only on a fresh test instance. The optional `--browser` flag also checks login, the mobile layout, OCR search and clearing a query in Chromium. Install the test dependencies with `npm ci` and `npx playwright install chromium` inside `tests/browser` first.

## Credits and license

Built by Jannik Reinhard and Fabian Peschke. [MIT license](LICENSE) · [Contributing](https://github.com/JayRHa/.github/blob/main/CONTRIBUTING.md) · [Report a security issue privately](https://github.com/JayRHa/document-manager/security/advisories/new)

<!-- jr-brand-footer:start -->
---

[Articles and guides](https://jannikreinhard.com/) · [Repository index](https://github.com/JayRHa/.github/blob/main/REPOSITORIES.md)
<!-- jr-brand-footer:end -->
