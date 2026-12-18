# Semantic Search Tool

A lightweight, privacy-first, local semantic search tool. Unlike traditional keyword search, this tool uses vector embeddings to understand the *meaning* of your files, allowing you to find documents based on concepts rather than exact word matches.

---

## 🚀 Quick Start (For End Users)

If you alread have the `search.exe` file, follow these simple steps to get started.

### 1. Setup
1. Create a new folder anywhere on your computer.
2. Place the `search.exe` file inside that folder.
3. Create a new text file in that same folder and name it `env.json`.
4. Open `env.json` in Notepad and paste the following, changing the paths to the folders you want to search:
```json
{
	"directories": [
		"C:/Users/YourName/Documents",
		"D:/MyProjects"
	],
	"exclusions": [
		".git",
		"node_modules",
		"venv",
		"__pycache__"
	],
	"extensions": ["txt", "md", "py", "js", "html", "css", "json", "yaml", "xml", "csv"],
	"model_path": "search_model",
	"model_name": "all-MiniL-L6-v2"
}
```

### 2. Index Your Files
Before you can search, the tool must "read" your files.
1. Open a Command Prompt or PowerShell window in your folder.
2. Run the following command:
   ```powershell
   .\search.exe --action=index
   ```
3. Wait for the progress bar to finish. The tool is now monitoring your folders for any changes in real-time. You can close the window after it starts monitoring if you do not care about updating the index dynamically.

### 3. Search
To find something, simply run the executable followed by your search terms in quotes:
```powershell
.\search.exe "that project about the reports"
.\search.exe "budget 2024"
.\search.exe "index"
```

---

## ⚙️ Running as a Windows Service (Advanced)

If you want the indexer to start automatically when your computer boots and run silently in the background, you can use **NSSM (Non-Sucking Service Manager)**.

### 1. Install NSSM
1. Download NSSM from [nssm.cc](https://nssm.cc/download).
2. Extract the `nssm.exe` (choose the version matching your system, e.g., `win64`) and place it in the same folder as `search.exe`.

### 2. Create the Service
1. Open PowerShell as **Administrator**.
2. Navigate to your folder and run:
   ```powershell
   .\nssm.exe install semsearch
   ```
3. A GUI window will pop up. Configure the following:
   - **Path:** Browse to and select `search.exe`.
   - **Startup directory:** This should automatically be the folder containing the `.exe`.
   - **Arguments:** `--action=index`
4. Click **Install service**.

### 3. Manage the Service
- **To start the service:** `.\nssm.exe start semsearch`
- **To stop the service:** `.\nssm.exe stop semsearch`
- **To remove the service:** `.\nssm.exe remove semsearch`
- You can also manage the service via the standard Windows **Services** app (`services.msc`).

---

## 🛠 Installation (For Developers)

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
| `all-MiniLM-L6-v2` | Tiny | Good | **Recommended.** Extremely fast, low RAM usage. |
| `all-mpnet-base-v2` | Medium | Great | Higher accuracy, slower, more RAM. |
| `paraphrase-multilingual-MiniLM-L12-v2` | Small | Good | Use this if your files are in multiple languages. |

## Usage (CLI)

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
