# Offline Doomsday Knowledge Vault

A Raspberry Pi-based offline Retrieval-Augmented Generation (RAG) system for survival knowledge in a hypothetical doomsday scenario. Uses `llama3.2:1b` and a curated document store to answer queries like "how to purify water" or "treat a sprained ankle." Built for peace of mind-better safe than sorry!

## Self Search
Curate your own document collection from public domain sources like [archive.org](https://archive.org), [who.int](https://who.int), [redcross.org](https://redcross.org), [ifixit.com](https://ifixit.com), or [arrl.org](https://arrl.org). Be cautious: avoid non-public, copyrighted, or sensitive military documents. Use at your own risk.

### mediagrab.py (Optional)
Searches for and downloads free, open-source survival documents.

1. Install dependencies:
   ```bash
   pip install requests beautifulsoup4 tldextract python-dotenv googlesearch-python
   # Optional (better search): pip install google-search-results
   ```
2. Set up SERPAPI key (optional, for enhanced search):
   - Get a key from [serpapi.com](https://serpapi.com).
   - Export it:
     ```bash
     export SERPAPI_KEY="your_key_here"
     ```
3. Run:
   ```bash
   python mediagrab.py \
     --queries "first aid manual" "ham radio shortwave guide" "electronics repair manual" \
     --domains "archive.org,who.int,redcross.org,ifixit.com,arrl.org" \
     --max-results 100 --depth 1
   ```
4. Check `downloads/` and `downloads/metadata.jsonl` for files and provenance.

#### Customization Ideas
- Add file-type filters (e.g., PDFs only for medical docs).
- Support OAuth/API for authenticated sources.
- Prefilter PDFs with a relevance classifier before indexing.
- Set up a cron job to refresh documents, downloading only new files using saved hashes.

## Prep Pi Survival AI Setup
Offline RAG system using `llama3.2:1b` and documents in `~/code/prep-pi/Documents`.

### Prerequisites
1. Install system dependencies:
   ```bash
   sudo apt update
   sudo apt install tesseract-ocr libtesseract-dev pdftk poppler-utils
   ```
2. Set up Python virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install ebooklib pytesseract pillow PyPDF2 sentence-transformers requests
   ```
3. Install and configure Ollama:
   ```bash
   curl -fsSL https://ollama.com/install.sh | sh
   ollama pull llama3.2:1b
   ```

### Running the Script
1. Place documents (.pdf, .png, .jpg, .epub, .json, .txt, .md) in `~/code/prep-pi/Documents`.
2. Start Ollama:
   ```bash
   export OLLAMA_REQUEST_TIMEOUT=300s
   ollama serve &
   ```
3. Run the script (first time with `--reindex`):
   ```bash
   source .venv/bin/activate
   python local_rag.py --reindex
   ```
   - Indexing may take time (e.g., 30 mins for 5376 chunks from 242 files).
   - Subsequent runs skip indexing unless files change: `python local_rag.py`.

### Notes
- **Supported Formats**: .pdf, .png, .jpg, .epub, .json, .txt, .md.
- **Unsupported Formats**: Skips .afphoto (Affinity Photo). Convert to .png/.jpg for OCR if needed.
- **Large PDFs**: Split big PDFs (>100,000 chars) to avoid memory issues:
  ```bash
  cd ~/code/prep-pi/Documents/First-Aide-Manuals
  pdftk large_file.pdf burst output split_%03d.pdf
  ```
- **OCR**: Tesseract extracts text from .png/.jpg (e.g., maps). Ensure `tesseract` is in PATH (`which tesseract`).
- **Database**: Stores embeddings in `rag_database.db`. Check size: `sqlite3 rag_database.db "SELECT COUNT(*) FROM embeddings"`.

## Troubleshooting
- **Indexing Slow**: Check memory (`free -m`). If low (<1 GiB free), split large PDFs or reduce `CHUNK_SIZE` in `local_rag.py`.
- **Ollama Errors**: Ensure `ollama serve` is running (`curl http://localhost:11434`). Restart with `OLLAMA_REQUEST_TIMEOUT=300s`.
- **OCR Issues**: Verify Tesseract (`tesseract --version`). Test: `python -c "from PIL import Image; import pytesseract; print(pytesseract.image_to_string(Image.open('test.png')))"`.

## Disclaimer
This is a personal project for hypothetical scenarios. Use responsibly and ensure all documents are legally obtained. This is not medical or safety advice, must not replace professional care, and has no warranty. You are soley responsible for adding your own media sources such as field, medical, farming, documents or manuals. If the model cannot find the information you are asking for it will use it's own knowledge base to answer the best way it can, but small models like this can make things up so use your judgement. This tool uses will fall back to the googlesearch-python if you do not use a SerpAPI key for searching for media with mediagrab.py. It is against Google's Terms of service to use python to search without a valid Google API key, so please ensure you are doing downloads which are legal and within the Terms of Service of your preference.
