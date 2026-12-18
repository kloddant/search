# Semantic Search Tool

A lightweight, privacy-first, local semantic search tool. Unlike traditional keyword search, this tool uses vector embeddings to understand the *meaning* of your files, allowing you to find documents based on concepts rather than exact word matches.

## Features
- **Semantic Retrieval:** Find files based on intent (e.g., searching for "financials" will find "Budget_2023.txt").
- **Local & Private:** No data ever leaves your machine. Everything is processed locally.
- **Hybrid Indexing:** Indexes the full content of text files and the filenames of binary files.
- **OS Agnostic:** Works on Windows, macOS, and Linux.
- **Resource Optimized:** Automatically detects CPU cores and RAM to optimize batch sizes and threading for maximum performance.
- **Low Overhead:** Uses a lean CPU-based vector index (FAISS) and lazy-loads AI models to save memory.

## Installation (For Developers)

### 1. Prerequisites
- Python 3.10+
- A virtual environment (recommended)

### 2. Setup
```bash
# Create virtual environment
python -m venv venv

# Activate (Windows)
.\venv\Scripts\activate
# Activate (Mac/Linux)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Packaging as an Executable (.exe)

To distribute this tool as a single standalone file, use PyInstaller. This bundles the Python interpreter, all libraries, and the AI model into one binary.

**Command:**
```bash
pyinstaller --onefile --collect-all sentence_transformers --collect-all faiss_cpu --collect-all kernels --add-data "semsearch_model;semsearch_model" search.py
```

**Note on Distribution:**
- The resulting `.exe` (found in the `dist` folder) is entirely self-contained.
- **The `env.json` file is NOT bundled into the executable.** The end-user must create their own `env.json` in the same folder as the `.exe` to configure their search paths and exclusions.

## Configuration (`env.json`)

The tool requires an `env.json` file in the same directory as the executable/script.

### Example Configuration
```json
{
	"directories": [
		"C:/Users/YourName/Documents",
		"D:/Projects"
	],
	"exclusions": [
		".git",
		"cache",
		"static",
		"node_modules",
		"venv",
		".venv",
		"__pycache__",
		".env",
		"env.json"
	],
	"extensions": ["txt", "md", "py", "js", "html", "css", "json", "yaml", "xml", "csv"],
	"model_path": "search_model",
	"model_name": "all-MiniLM-L6-v2"
}
```

### Configuration Details:
- **`directories`**: List of folders to index.
- **`exclusions`**: List of folder names or absolute paths to skip. This is used to avoid indexing "noise" like `.git` or `node_modules`.
- **`extensions`**: List of text-based extensions to index by content (omit the leading dot).
- **`model_path`**: Optional path to a locally saved model. If omitted, the tool checks the system temp folder or downloads a fresh copy.

### ⚠️ Important: Changing the Configuration
The tool uses a **unique hash** of the entire `env.json` file to identify the index. 
- If you change any value in `env.json` (e.g., add a new directory or change an exclusion), the tool will recognize it as a new project configuration.
- It will automatically create a **new, separate index** for the updated configuration to ensure search results remain accurate and consistent.

## Model Options (`model_name`)

The tool uses `sentence-transformers`. You can change the `model_name` in `env.json` depending on your needs:

| Model Name | Size | Quality | Best Use Case |
| :--- | :--- | :--- | :--- |
| `all-MiniL-L6-v2` | Tiny | Good | **Recommended.** Extremely fast, low RAM usage. |
| `all-mpnet-base-v2` | Medium | Great | Higher accuracy, slower, more RAM. |
| `paraphrase-multilingual-MiniLM-L12-v2` | Small | Good | Use this if your files are in multiple languages. |

## Usage

### 1. Download the Model
Before running for the first time, download the model to your local cache:
```bash
python search.py --action=download
```
*Optional: Provide a custom path to save the model: `python search.py --action=download "C:/MyModels/search_model"`*

### 2. Start the Indexing Service
This will perform an initial scan and then monitor your folders for changes in real-time.
```bash
python search.py --action=index
```
*Note: For Windows users, it is recommended to run this via **NSSM** as a background service.*

### 3. Perform a Search
Simply pass your query as arguments. No need for a "search" keyword.
```bash
python search.py "that python script with the vector logic"
python search.py "tax returns 2022"
python search.py "index"
```
*Optional: Limit the number of results returned:*
```bash
python search.py --limit=5 "my search query"
```

## How it Works
1. **Text Files:** The tool reads the content of files with extensions listed in `env.json`. It breaks long files into overlapping chunks and creates a vector embedding for each chunk.
2. **Binary Files:** For files like PDFs, Images, or EXEs, the tool only indexes the filename.
3. **Storage:** Vectors are stored in a FAISS index and file paths are stored in a SQLite database, both located in your system's temporary directory to keep the application folder clean.
4. **Resource Scaling:** The tool detects your CPU core count and available RAM to automatically determine the optimal batch size and thread count, preventing CPU thrashing on high-end machines.
