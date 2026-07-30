# Resume Tailor AI - Project Overview

## What is Resume Tailor AI?

Resume Tailor AI is an automated, AI-driven application designed to help job seekers tailor their existing resumes to match specific Job Descriptions (JDs). It takes a user's base resume (in LaTeX format) and a target job description, analyzes the gaps between them, and intelligently rewrites the resume's bullet points to highlight relevant skills and experiences while maintaining perfect grammar and formatting. 

The system is optimized for speed and determinism, leveraging a single-batch LLM pipeline coupled with robust deterministic post-processing.

---

## How It Works: The Core Pipeline

The application operates through a streamlined pipeline, transforming a base resume into a highly targeted application document:

1. **Input & Parsing:**
   - The user provides their base resume in LaTeX format and the text of the target Job Description via the frontend interface.
   - The **LaTeX Service** parses the `.tex` file into a structured JSON representation (extracting summary, experience, education, skills, projects, etc.).

2. **Job Description Analysis (`jd_service.py`):**
   - The system analyzes the JD text to extract critical information: the target role, must-have skills, core responsibilities, and specific emphasis terms. 
   - It categorizes these requirements and identifies key signals that the resume needs to address.

3. **Strategic Matching & Gap Analysis (`match_service.py`):**
   - The parsed resume is compared against the JD analysis.
   - The system calculates alignment scores for keywords, required skills, and seniority levels.
   - **Strategic Gap Analysis** identifies critical missing skills and suggests "pivot hints"—ways to reframe existing experience to meet JD requirements (e.g., reframing CI/CD experience if Kubernetes is requested).

4. **Batch LLM Rewriting (`rewrite_agent_service.py`):**
   - Instead of making multiple slow LLM calls for each bullet point, the system batches the entire resume (experience and projects) into a single, highly constrained prompt.
   - The AI acts as a strict "Engineering Hiring Manager," rewriting bullets to follow the formula: `[Strong Action Verb] + [Product/Feature] + [Technical Method] + [Business Impact]`.
   - It seamlessly integrates JD keywords without exaggeration.

5. **Deterministic Post-Processing (`bullet_postprocessor.py`):**
   - Because LLMs can hallucinate or introduce formatting errors, the raw LLM output is passed through a pure Python post-processor.
   - This ensures perfect grammar, enforces complete sentences, prevents truncation, and applies formatting rules (e.g., proper hyphenation, no slashed tech like "C/C++").

6. **LaTeX Generation (`tex_export_service.py`):**
   - The intelligently rewritten bullets and tailored summary are injected back into the original LaTeX template.
   - The system produces a clean, compilable `.tex` file and a PDF ready for the user to submit.

---

## Technologies Used & Their Roles

### Backend
The backend is the engine of the application, handling all the heavy lifting, AI interactions, and text processing.

* **Python:** The core programming language used for all backend logic, text processing, and regex operations.
* **FastAPI:** A modern, high-performance web framework for building the backend APIs. It exposes endpoints for the frontend to upload resumes, send JD text, and trigger the tailoring pipeline (`main.py`).
* **Ollama (`ollama_service.py`):** Used to interact with local Large Language Models (LLMs). This powers the AI rewriting capabilities, ensuring privacy and control over the inference process.
* **Regular Expressions (Regex):** Heavily utilized across the services (`jd_service.py`, `match_service.py`, `bullet_postprocessor.py`) for deterministic text extraction, keyword matching, and strict formatting enforcement.

### Frontend
The frontend provides a responsive and intuitive user interface for interacting with the AI pipeline.

* **Next.js (v16):** The React framework used for building the web application. It handles routing and server-side rendering, providing a robust foundation for the user interface.
* **React (v19):** The UI library used to build the interactive components of the application (e.g., text areas for JDs, file uploads for resumes, and loading states).
* **Tailwind CSS (v4):** A utility-first CSS framework used for styling the application. It ensures the interface is modern, responsive, and visually appealing without writing custom CSS files.
* **TypeScript:** Adds static typing to the frontend code, improving developer experience and reducing runtime errors by catching type mismatches during development.

### Data & Templating
* **LaTeX (.tex):** The chosen format for resumes. LaTeX ensures pixel-perfect, professional formatting that ATS (Applicant Tracking Systems) can easily parse, while allowing the backend to programmatically replace sections of text cleanly.
