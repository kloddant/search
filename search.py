import os, sys, sqlite3, time, json, shutil, tempfile, hashlib
import faiss
import psutil
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from sentence_transformers import SentenceTransformer
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Force thread limits to prevent CPU thrashing on high-core machines
os.environ["OMP_NUM_THREADS"] = "4"
os.environ["MKL_NUM_THREADS"] = "4"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

class Search:
	# Class Attributes
	config: dict = {}
	_model: SentenceTransformer | None = None
	system_temp_dir: str = tempfile.gettempdir()
	
	# These will be initialized in load_config based on the config hash
	db_path: str = ""
	index_path: str = ""
	
	# Resource-based parameters
	batch_size: int = 32
	max_workers: int = 4

	@classmethod
	def load_config(cls) -> None:
		base_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(__file__)
		config_path = os.path.join(base_dir, "env.json")
		
		if not os.path.exists(config_path):
			print("Error: env.json not found in {0}".format(base_dir))
			sys.exit(1)
			
		with open(config_path, 'r', encoding='utf-8') as f:
			config_raw = f.read()
			cls.config = json.loads(config_raw)
		
		# Hash the entire config file to ensure any change (extensions, exclusions, etc) creates a new index
		config_hash = hashlib.md5(config_raw.encode()).hexdigest()[:8]
		cls.db_path = os.path.join(cls.system_temp_dir, "semsearch_{0}.db".format(config_hash))
		cls.index_path = os.path.join(cls.system_temp_dir, "semsearch_{0}.index".format(config_hash))
		
		cls.optimize_resources()

	@classmethod
	def optimize_resources(cls) -> None:
		cpu_count = psutil.cpu_count(logical=True) or 4
		ram_gb = psutil.virtual_memory().total / (1024**3)
		cls.max_workers = max(1, cpu_count // 2)
		cls.batch_size = min(int(round(ram_gb) * 4), 128)
			
		print("Resource Optimization: {0} cores detected, {1:.1f}GB RAM. Batch Size: {2}, Workers: {3}".format(
			cpu_count, ram_gb, cls.batch_size, cls.max_workers
		))

	@classmethod
	def get_model_path(cls) -> str:
		base_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(__file__)
		
		# 1. Check env.json explicit path
		model_cfg = cls.config.get("model_path")
		if model_cfg:
			full_path = model_cfg if os.path.isabs(model_cfg) else os.path.join(base_dir, model_cfg)
			if os.path.isdir(full_path):
				return full_path
		
		# 2. Check PyInstaller internal temp folder (_MEIPASS)
		if getattr(sys, 'frozen', False):
			internal_path = os.path.join(sys._MEIPASS, "semsearch_model")
			if os.path.isdir(internal_path):
				return internal_path
		
		# 3. Check system temp cache
		temp_cache = os.path.join(cls.system_temp_dir, "semsearch_model")
		if os.path.isdir(temp_cache):
			return temp_cache
		
		return ""

	@classmethod
	def get_model(cls) -> SentenceTransformer:
		if cls._model is not None:
			return cls._model
		
		path = cls.get_model_path()
		
		if path:
			cls._model = SentenceTransformer(path)
		else:
			print("Model not found locally. Downloading from HuggingFace...")
			cls._model = SentenceTransformer(cls.config["model_name"])
			temp_cache = os.path.join(cls.system_temp_dir, "semsearch_model")
			cls._model.save(temp_cache)
			print("Model cached to: {0}".format(temp_cache))
			
		return cls._model

	@staticmethod
	def get_text_content(file_path: str, extensions: list) -> str | None:
		ext = os.path.splitext(file_path)[1].lower().lstrip('.')
		if ext in extensions:
			try:
				with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
					return f.read()
			except (OSError, UnicodeDecodeError):
				return None
		try:
			with open(file_path, 'rb') as f:
				chunk = f.read(1024)
				if b'\x00' in chunk:
					return None
				return chunk.decode('utf-8', errors='ignore')
		except (OSError, UnicodeDecodeError):
			return None

	@classmethod
	def process_file_to_chunks(cls, file_path: str) -> list[tuple[str, str]]:
		filename = os.path.basename(file_path)
		content = cls.get_text_content(file_path, cls.config["extensions"])
		chunks = []
		if content:
			text_chunks = [content[i:i+1000] for i in range(0, len(content), 800)]
			for c in text_chunks:
				chunks.append(("File: {0} | {1}".format(filename, c), file_path))
		else:
			chunks.append(("File: {0}".format(filename), file_path))
		return chunks

	@classmethod
	def index_batch(cls, batch_data: list[tuple[str, str]], faiss_index: faiss.IndexFlatL2, db_conn: sqlite3.Connection) -> None:
		texts, paths = zip(*batch_data)
		model = cls.get_model()
		vectors = model.encode(texts, batch_size=cls.batch_size).astype('float32')
		faiss_index.add(vectors)
		cursor = db_conn.cursor()
		mappings = [(faiss_index.ntotal - len(paths) + i, path) for i, path in enumerate(paths)]
		cursor.executemany("INSERT INTO mappings (vector_id, path) VALUES (?, ?)", mappings)
		db_conn.commit()

	@classmethod
	def run_indexer(cls) -> None:
		print("Starting Indexer Service...")
		conn = sqlite3.connect(cls.db_path)
		conn.execute("CREATE TABLE IF NOT EXISTS mappings (vector_id INTEGER, path TEXT)")
		
		if os.path.exists(cls.index_path):
			os.remove(cls.index_path)
			os.remove(cls.db_path)
			conn = sqlite3.connect(cls.db_path)
			conn.execute("CREATE TABLE IF NOT EXISTS mappings (vector_id INTEGER, path TEXT)")
		
		index = faiss.IndexFlatL2(384)

		exclusions = cls.config.get("exclusions", [])
		all_files = []
		
		for directory in cls.config["directories"]:
			for root, dirs, files in os.walk(directory):
				dirs[:] = [d for d in dirs if d not in exclusions and os.path.join(root, d) not in exclusions]
				for file in files:
					file_path = os.path.join(root, file)
					if file in exclusions or file_path in exclusions:
						continue
					all_files.append(file_path)
		
		total_files = len(all_files)
		print("Processing {0} files using {1} workers...".format(total_files, cls.max_workers))
		
		all_chunks = []
		start_time = time.perf_counter()
		
		with ThreadPoolExecutor(max_workers=cls.max_workers) as executor:
			future_to_file = {executor.submit(cls.process_file_to_chunks, f): f for f in all_files}
			for i, future in enumerate(as_completed(future_to_file), 1):
				all_chunks.extend(future.result())
				if i % 100 == 0 or i == total_files:
					elapsed = time.perf_counter() - start_time
					files_per_sec = i / elapsed
					remaining_files = total_files - i
					remaining_seconds = remaining_files / files_per_sec if files_per_sec > 0 else 0
					end_time = datetime.now() + timedelta(seconds=remaining_seconds)
					sys.stdout.write("\rFiles: {0}/{1} | Speed: {2:.1f} f/s | Remaining: {3:.1f}s | Est. End: {4}".format(
						i, total_files, files_per_sec, remaining_seconds, end_time.strftime("%H:%M:%S")
					))
					sys.stdout.flush()
		
		print("\nGathering complete. Total chunks to encode: {0}".format(len(all_chunks)))
		
		total_chunks = len(all_chunks)
		total_batches = (total_chunks + cls.batch_size - 1) // cls.batch_size
		print("Encoding {0} chunks in {1} batches...".format(total_chunks, total_batches))
		
		batch_start_time = time.perf_counter()
		for i in range(0, total_chunks, cls.batch_size):
			batch = all_chunks[i : i + cls.batch_size]
			cls.index_batch(batch, index, conn)
			
			batches_done = (i // cls.batch_size) + 1
			elapsed = time.perf_counter() - batch_start_time
			avg_batch_time = elapsed / batches_done
			remaining_batches = total_batches - batches_done
			remaining_seconds = remaining_batches * avg_batch_time
			end_time = datetime.now() + timedelta(seconds=remaining_seconds)
			
			sys.stdout.write("\rProgress: {0}/{1} batches | Avg: {2:.2f}s/batch | Remaining: {3:.1f}s | Est. End: {4}".format(
				batches_done, total_batches, avg_batch_time, remaining_seconds, end_time.strftime("%H:%M:%S")
			))
			sys.stdout.flush()
		
		print("\nFinalizing index...")
		faiss.write_index(index, cls.index_path)
		
		class UpdateHandler(FileSystemEventHandler):
			def on_modified(self, event):
				if not event.is_directory:
					chunks = Search.process_file_to_chunks(event.src_path)
					Search.index_batch(chunks, index, conn)
					faiss.write_index(index, cls.index_path)

		event_handler = UpdateHandler()
		observer = Observer()
		for directory in cls.config["directories"]:
			observer.schedule(event_handler, directory, recursive=True)
		
		observer.start()
		print("Indexing complete. Monitoring for changes...")
		try:
			while True:
				time.sleep(3600)
		except KeyboardInterrupt:
			observer.stop()
		observer.join()

	@classmethod
	def run_search(cls, query: str, limit: int = 100) -> None:
		if not os.path.exists(cls.index_path):
			print("Index not found. Please run the indexer first.")
			return
		
		index = faiss.read_index(cls.index_path)
		conn = sqlite3.connect(cls.db_path)
		
		query_vector = cls.get_model().encode([query]).astype('float32')
		distances, indices = index.search(query_vector, k=limit * 10)
		
		seen_paths = set()
		results = []
		
		for idx in indices[0]:
			if idx == -1:
				continue
			res = conn.execute(
				"SELECT path FROM mappings WHERE vector_id = ?",
				(int(idx),),
			).fetchone()
			if res:
				path = res[0]
				if path not in seen_paths:
					seen_paths.add(path)
					results.append(path)
			
			if len(results) >= limit:
				break
		
		for path in results:
			print(path)

	@classmethod
	def run_download(cls, custom_path: str | None = None) -> None:
		base_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(__file__)
		
		if custom_path:
			dest_path = custom_path if os.path.isabs(custom_path) else os.path.join(base_dir, custom_path)
		else:
			dest_path = os.path.join(cls.system_temp_dir, "semsearch_model")
			
		print("Downloading model to {0}...".format(dest_path))
		
		try:
			model = SentenceTransformer(cls.config["model_name"])
			model.save(dest_path)
			print("Successfully downloaded and saved model to {0}".format(dest_path))
		except Exception as e:
			print("Failed to download model: {0}".format(e))

# --- MAIN ENTRY POINT ---

if __name__ == "__main__":
	Search.load_config()
	
	if len(sys.argv) < 2:
		print("Usage: python search.py [\"query\"] OR python search.py --action=index OR python search.py --action=download [path] OR python search.py --limit=N \"query\"")
		sys.exit(1)

	first_arg = sys.argv[1]

	if first_arg == "--action=index":
		Search.run_indexer()
	elif first_arg == "--action=download":
		path = sys.argv[2] if len(sys.argv) > 2 else None
		Search.run_download(path)
	else:
		limit = 100
		query_args = []
		
		for arg in sys.argv[1:]:
			if arg.startswith("--limit="):
				try:
					limit = int(arg.split("=")[1])
				except (ValueError, IndexError):
					pass
			else:
				query_args.append(arg)
		
		query = " ".join(query_args)
		if not query:
			print("Please provide a search query.")
		else:
			Search.run_search(query, limit=limit)
