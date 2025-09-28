import os
import sqlite3
import argparse
import hashlib
import json
from sentence_transformers import SentenceTransformer
import numpy as np
import requests
from PIL import Image
import pytesseract
import PyPDF2
from ebooklib import epub
import io

# Configuration
DOCS_DIR = os.path.expanduser("~/code/prep-pi/Documents")  # Your path
OLLAMA_URL = "http://localhost:11434/api/chat"  # Chat endpoint
MODEL_NAME = "llama3.2:1b"  # Lightweight Llama 3.2 1B
EMBEDDING_MODEL = "all-MiniLM-L6-v2"  # Lightweight embedding model
CHUNK_SIZE = 200  # Smaller chunks for Pi
DB_PATH = "rag_database.db"  # SQLite database
INDEX_FILE = "last_indexed.json"  # Track file changes
TOP_K = 2  # Fewer chunks for faster processing
MAX_TEXT_SIZE = 100000  # Skip files with >100,000 chars

# Initialize embedding model
embedder = SentenceTransformer(EMBEDDING_MODEL)

# Check if Ollama server is running
def check_ollama():
    try:
        response = requests.get("http://localhost:11434", timeout=5)
        return response.status_code == 200
    except requests.ConnectionError:
        return False

# Initialize SQLite database
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS embeddings
                 (id INTEGER PRIMARY KEY, chunk TEXT, embedding BLOB, file_name TEXT)''')
    conn.commit()
    conn.close()

# Calculate file hash
def get_file_hash(file_path):
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hasher.update(chunk)
    return hasher.hexdigest()

# Check if files changed since last index
def files_changed():
    current_files = {}
    for root, _, files in os.walk(DOCS_DIR):
        for file in files:
            file_path = os.path.join(root, file)
            current_files[file_path] = {
                "hash": get_file_hash(file_path),
                "mtime": os.path.getmtime(file_path)
            }
    
    try:
        with open(INDEX_FILE, "r") as f:
            last_indexed = json.load(f)
    except FileNotFoundError:
        last_indexed = {}
    
    if set(current_files.keys()) != set(last_indexed.keys()):
        return True
    for file_path, info in current_files.items():
        if file_path not in last_indexed:
            return True
        if info["hash"] != last_indexed[file_path]["hash"] or info["mtime"] != last_indexed[file_path]["mtime"]:
            return True
    return False

# Save current file state
def save_index_state():
    current_files = {}
    for root, _, files in os.walk(DOCS_DIR):
        for file in files:
            file_path = os.path.join(root, file)
            current_files[file_path] = {
                "hash": get_file_hash(file_path),
                "mtime": os.path.getmtime(file_path)
            }
    with open(INDEX_FILE, "w") as f:
        json.dump(current_files, f, indent=2)

# Read and chunk documents
def read_documents():
    documents = []
    if not os.path.exists(DOCS_DIR):
        print(f"Error: Directory {DOCS_DIR} does not exist. Please create it and add your documents.")
        return documents
    
    files_found = False
    for root, _, files in os.walk(DOCS_DIR):
        if files:
            files_found = True
            print(f"Scanning files in {root}: {len(files)} found")
        for file in files:
            file_path = os.path.join(root, file)
            print(f"Processing {file_path}")
            text = ""
            if file.endswith(".pdf"):
                try:
                    with open(file_path, "rb") as f:
                        pdf = PyPDF2.PdfReader(f)
                        text = "".join(page.extract_text() or "" for page in pdf.pages)
                        print(f"Extracted {len(text)} chars from PDF {file}")
                        if len(text) > MAX_TEXT_SIZE:
                            print(f"Skipping {file}: Text too large ({len(text)} chars > {MAX_TEXT_SIZE} limit).")
                            continue
                except Exception as e:
                    print(f"Error reading PDF {file}: {e}")
                    continue
            elif file.endswith(".txt") or file.endswith(".md"):
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        text = f.read()
                        print(f"Extracted {len(text)} chars from {file}")
                        if len(text) > MAX_TEXT_SIZE:
                            print(f"Skipping {file}: Text too large ({len(text)} chars > {MAX_TEXT_SIZE} limit).")
                            continue
                except Exception as e:
                    print(f"Error reading {file}: {e}")
                    continue
            elif file.endswith(".epub"):
                try:
                    book = epub.read_epub(file_path)
                    text = "".join(item.get_body_content().decode('utf-8') if item.get_body_content() else "" 
                                   for item in book.get_items_of_type(epub.ITEM_DOCUMENT))
                    print(f"Extracted {len(text)} chars from EPUB {file}")
                    if len(text) > MAX_TEXT_SIZE:
                        print(f"Skipping {file}: Text too large ({len(text)} chars > {MAX_TEXT_SIZE} limit).")
                        continue
                except Exception as e:
                    print(f"Error reading EPUB {file}: {e}")
                    continue
            elif file.endswith(".json"):
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        text = json.dumps(data, indent=2)
                        print(f"Extracted {len(text)} chars from JSON {file}")
                        if len(text) > MAX_TEXT_SIZE:
                            print(f"Skipping {file}: Text too large ({len(text)} chars > {MAX_TEXT_SIZE} limit).")
                            continue
                except Exception as e:
                    print(f"Error reading JSON {file}: {e}")
                    continue
            elif file.endswith((".png", ".jpg", ".jpeg")):
                try:
                    img = Image.open(file_path)
                    text = pytesseract.image_to_string(img)
                    print(f"Extracted {len(text)} chars from image {file} via OCR")
                    if len(text) > MAX_TEXT_SIZE:
                        print(f"Skipping {file}: Text too large ({len(text)} chars > {MAX_TEXT_SIZE} limit).")
                        continue
                except Exception as e:
                    if "tesseract is not installed" in str(e).lower():
                        print(f"Error: Tesseract not found for {file}. Install with 'sudo apt install tesseract-ocr libtesseract-dev' and ensure it's in PATH.")
                    else:
                        print(f"Error OCR on image {file}: {e}")
                    continue
            else:
                print(f"Skipping unsupported file {file}. Convert .afphoto to .png/.jpg for OCR if needed.")
                continue
            
            if text.strip():
                chunks = [text[i:i+CHUNK_SIZE] for i in range(0, len(text), CHUNK_SIZE)]
                documents.extend((chunk.strip(), file) for chunk in chunks if chunk.strip())
                print(f"Created {len(chunks)} chunks for {file}")
    
    if not files_found:
        print(f"Warning: No files found in {DOCS_DIR}. Please add .png, .jpg, .pdf, .epub, .json, .txt, or .md files.")
    return documents

# Generate and store embeddings
def index_documents():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM embeddings")  # Clear old embeddings
    documents = read_documents()
    if not documents:
        print("No documents indexed. Check your files in ~/code/prep-pi/Documents.")
    for i, (chunk, file_name) in enumerate(documents):
        print(f"Embedding chunk {i+1}/{len(documents)} for {file_name}...")
        embedding = embedder.encode(chunk, convert_to_numpy=True)
        c.execute("INSERT INTO embeddings (id, chunk, embedding, file_name) VALUES (?, ?, ?, ?)",
                  (i, chunk, embedding.tobytes(), file_name))
    conn.commit()
    conn.close()
    save_index_state()
    print(f"Indexed {len(documents)} chunks from {len(set(f for _, f in documents))} files.")
    # Check if database is empty
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM embeddings")
    count = c.fetchone()[0]
    conn.close()
    if count == 0:
        print("Warning: Database is empty. Ensure files in ~/code/prep-pi/Documents are readable (.png, .jpg, .pdf, .epub, .json, .txt, .md).")

# Retrieve relevant chunks
def retrieve_chunks(query, top_k=TOP_K):
    query_embedding = embedder.encode(query, convert_to_numpy=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT chunk, embedding, file_name FROM embeddings")
    results = []
    for chunk, emb_bytes, file_name in c.fetchall():
        embedding = np.frombuffer(emb_bytes, dtype=np.float32)
        similarity = np.dot(query_embedding, embedding) / (np.linalg.norm(query_embedding) * np.linalg.norm(embedding))
        results.append((chunk, similarity, file_name))
    conn.close()
    results.sort(key=lambda x: x[1], reverse=True)
    if not results:
        print("Warning: No indexed chunks available. Run with --reindex if documents are added.")
    return results[:top_k]

# Query Ollama with RAG (using /api/chat)
# Query Ollama with RAG (using /api/chat)
def query_ollama(query):
    if not check_ollama():
        return f"Ollama not running at localhost:11434. Start it with: export OLLAMA_REQUEST_TIMEOUT=300s && ollama serve &"
    
    relevant_chunks = retrieve_chunks(query)
    if relevant_chunks:
        context = "\n".join([f"{chunk[2]}: {chunk[0]}" for chunk in relevant_chunks])
        messages = [
            {"role": "system", "content": f"You are a helpful companion in a hypothetical doomsday scenario. Use only this context from my personal notes and documents: {context}. Answer concisely, practically, and based solely on the context. If unclear or no match, say 'No relevant info in your notes.' Do not moralize or add external advice."},
            {"role": "user", "content": query}
        ]
    else:
        messages = [
            {"role": "system", "content": "You are a helpful companion in a hypothetical doomsday scenario. No relevant documents found in my notes. Answer concisely from your general knowledge, focusing on practical survival tips. If risky or unclear, say 'Not recommended without proper equipment-check your notes for alternatives.' Do not moralize."},
            {"role": "user", "content": query}
        ]
    
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": True
    }
    try:
        response = requests.post(OLLAMA_URL, json=payload, stream=True, timeout=600)
        if response.status_code != 200:
            return f"Ollama error: {response.status_code} - {response.text}"
        
        full_response = ""
        for line in response.iter_lines():
            if line:
                try:
                    data = json.loads(line.decode('utf-8'))
                    if "message" in data and "content" in data["message"]:
                        content = data["message"]["content"]
                        print(content, end="", flush=True)
                        full_response += content
                    if data.get("done", False):
                        break
                except json.JSONDecodeError:
                    continue
        print()  # New line after streaming
        return full_response
    except Exception as e:
        return f"Connection error: {e}. Ensure 'ollama serve' is running with OLLAMA_REQUEST_TIMEOUT=300s."

# Interactive query loop
def interactive_query():
    print("\n=== Offline RAG Chat - Ask away! Type 'quit' to exit. ===")
    while True:
        query = input("\nYou: ").strip()
        if query.lower() in ['quit', 'exit', 'bye']:
            print("Catch you later, partner! 💋")
            break
        if not query:
            continue
        print("AI: ", end="", flush=True)
        answer = query_ollama(query)
        if answer.startswith("Ollama error") or answer.startswith("Connection error"):
            print(answer)

# Main function
def main():
    parser = argparse.ArgumentParser(description="Local RAG with Ollama")
    parser.add_argument("--reindex", action="store_true", help="Force reindexing of documents")
    args = parser.parse_args()

    # Check if reindexing is needed
    if args.reindex or files_changed() or not os.path.exists(DB_PATH):
        print("Indexing documents...")
        index_documents()
        print("Indexing complete.")
    else:
        print("No new or changed documents detected. Using existing index.")

    if not check_ollama():
        print("Ollama not detected. Start it with: export OLLAMA_REQUEST_TIMEOUT=300s && ollama serve &")
        return

    interactive_query()

if __name__ == "__main__":
    main()
