# ExamCraft AI
**An Intelligent, Syllabus-Aware Examination Generation and Adaptive Assessment Platform**

## Setup & Installation

1. **Create & activate a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure PostgreSQL & Environment Variables**
   - Create a PostgreSQL database (e.g., `createdb examcraft_ai`).
   - Run the schema script (or let `init_db()` create tables automatically):
     ```bash
     psql -d examcraft_ai -f database/schema.sql
     ```
   - Copy `.env.example` to `.env` and fill in `DATABASE_URL` and `GEMINI_API_KEY`.

4. **Seed Sample Data (Optional)**
   ```bash
   python -m database.seed
   ```
   - Educator Demo: `educator@examcraft.ai` / `Educator123!`
   - Student Demo: `student@examcraft.ai` / `Student123!`

5. **Run the Application**
   ```bash
   streamlit run app.py
   ```

6. **Run Automated Tests**
   ```bash
   pytest -v
   ```
```

---

## Verification & Scope Notes
- Every workflow in **Module 1** (upload, PyMuPDF extraction, NLTK chunking, Gemini syllabus extraction + manual editing, RAG question generation, source verification, SentenceTransformer/TF-IDF duplicate detection, Question Bank) and **Module 2** (manual/auto-balanced exam assembly, unit-wise syllabus coverage & difficulty balance checks, ReportLab PDF export, timed student portal, Gemini descriptive evaluation + educator human-in-the-loop review & release, Plotly analytics, and performance-backed revision + practice generation) is implemented end-to-end and wired to PostgreSQL + ChromaDB.
- Note on OCR: Scanned/image-only PDFs are explicitly detected and rejected with a clear message; optional OCR (`pytesseract`) is not bundled so the installation stays lightweight without requiring external Tesseract system binaries.
- Execution note: This environment does not include filesystem/terminal tools, so please save the files into the folder structure above and execute `pytest -v` and `streamlit run app.py` locally after setting `.env`.

