Offline Doomsday Knowledge Vault
A Raspberry Pi-based offline Retrieval-Augmented Generation (RAG) system for survival knowledge in a hypothetical doomsday scenario. Uses llama3.2:1b and a curated document store to answer queries like "how to purify water" or "treat a sprained ankle." Built for peace of mind-better safe than sorry!
Self Search
Curate your own document collection from public domain sources like archive.org, who.int, redcross.org, ifixit.com, or arrl.org. Be cautious: avoid non-public, copyrighted, or sensitive military documents. Use at your own risk.
fetch_docs.py (Optional)
Searches for and downloads free, open-source survival documents.

Install dependencies:pip install requests beautifulsoup4 tldextract python-dotenv googlesearch-python
# Optional (better search): pip install google-search-results


Set up SERPAPI key (optional, for enhanced search):
Get a key from serpapi.com.
Export it:export SERPAPI_KEY="your_key_here"




Run:python fetch_docs.py \
  --queries "first aid manual" "ham radio shortwave guide" "electronics repair manual" \
  --domains "archive.org,who.int,redcross.org,ifixit.com,arrl.org" \
  --max-results 100 --depth 1


Check downloads/ and downloads/metadata.jsonl for files and provenance.

Customization Ideas

Add file-type filters (e.g., PDFs only for medical docs).
Support OAuth/API for authenticated sources.
Prefilter PDFs with a relevance classifier before indexing.
Set up a cron job to refresh documents, downloading only new files using saved hashes.

Prep Pi Survival AI Setup
Offline RAG system using llama3.2:1b and documents in ~/code/prep-pi/Documents.
Prerequisites

Install system dependencies:sudo apt update
sudo apt install tesseract-ocr libtesseract-dev pdftk poppler-utils


Set up Python virtual environment:python -m venv .venv
source .venv/bin/activate
pip install ebooklib pytesseract pillow PyPDF2 sentence-transformers requests


Install and configure Ollama:curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.2:1b



Running the Script

Place documents (.pdf, .png, .jpg, .epub, .json, .txt, .md) in ~/code/prep-pi/Documents.
Start Ollama:export OLLAMA_REQUEST_TIMEOUT=300s
ollama serve &


Run the script (first time with --reindex):source .venv/bin/activate
python local_rag.py --reindex


Indexing may take time (e.g., 30 mins for 5376 chunks from 242 files).
Subsequent runs skip indexing unless files change: python local_rag.py.



Notes

Supported Formats: .pdf, .png, .jpg, .epub, .json, .txt, .md.
Unsupported Formats: Skips .afphoto (Affinity Photo). Convert to .png/.jpg for OCR if needed.
Large PDFs: Split big PDFs (>100,000 chars) to avoid memory issues:cd ~/code/prep-pi/Documents/First-Aide-Manuals
pdftk large_file.pdf burst output split_%03d.pdf


OCR: Tesseract extracts text from .png/.jpg (e.g., maps). Ensure tesseract is in PATH (which tesseract).
Database: Stores embeddings in rag_database.db. Check size: sqlite3 rag_database.db "SELECT COUNT(*) FROM embeddings".

GitHub Setup

Create a private repository on GitHub to keep your survival prep secure.
Initialize local repo:cd ~/code/prep-pi
git init
echo -e "rag_database.db\nlast_indexed.json\nDocuments/\n*.pdf\n*.png\n*.jpg\n*.epub\n*.json\n*.txt\n*.md\n*.afphoto" > .gitignore
git add local_rag.py README.md .gitignore
git commit -m "Initial commit: Offline RAG survival AI"


Push to GitHub:git remote add origin https://github.com/yourusername/prep-pi-survival-ai.git
git push -u origin main



Troubleshooting

Indexing Slow: Check memory (free -m). If low (<1 GiB free), split large PDFs or reduce CHUNK_SIZE in local_rag.py.
Ollama Errors: Ensure ollama serve is running (curl http://localhost:11434). Restart with OLLAMA_REQUEST_TIMEOUT=300s.
OCR Issues: Verify Tesseract (tesseract --version). Test: python -c "from PIL import Image; import pytesseract; print(pytesseract.image_to_string(Image.open('test.png')))".

Disclaimer
This is a personal project for hypothetical scenarios. Use responsibly and ensure all documents are legally obtained.
